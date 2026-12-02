"""Topology Understanding & Normalization Engine (Phase 14.0 & 14.1).

Supports:
1. Draw.io XML (.drawio / .xml) diagram parsing.
2. Written topology & requirement text extraction.
3. Image/screenshot visual graph + OCR understanding (OpenCV + pluggable/Windows OCR).
4. PDF document text/diagram extraction.
5. Ambiguity detection with explicit user clarification & proposed interpretations.
6. Normalization into NAC's Universal Network Topology Model (UNTMTopology v1.1.0).
"""
import base64
import ipaddress
import json
import math
import os
import re
from typing import Any, Callable, Dict, List, Optional, Tuple
import httpx
from pydantic import BaseModel, Field

try:
    import defusedxml.ElementTree as ET
except ImportError:
    import xml.etree.ElementTree as ET

import cv2
import numpy as np

from app.core.logging import logger
from app.importers.pnetlab_parser import infer_interface_type, infer_link_type
from app.schemas.untm import (
    ConnectionModel,
    DeviceModel,
    DevicePosition,
    DeviceRole,
    InterfaceModel,
    UNTMTopology,
)


class TopologyAmbiguity(BaseModel):
    """Represents an uncertainty detected during diagram/text interpretation."""
    id: str
    category: str  # e.g., 'missing_ip', 'ambiguous_role', 'unlinked_device', 'unclear_interface', 'missing_vlan'
    severity: str = "warning"  # 'warning' | 'blocking'
    description: str
    question: str
    proposed_interpretation: str
    affected_items: List[str] = Field(default_factory=list)
    resolved: bool = False
    user_answer: Optional[str] = None


class TopologyInterpretationResult(BaseModel):
    """Output of the topology understanding engine before/after clarification."""
    topology: UNTMTopology
    ambiguities: List[TopologyAmbiguity] = Field(default_factory=list)
    needs_clarification: bool = False
    confidence: float = 1.0
    source_format: str = "text"
    extracted_requirements: Dict[str, Any] = Field(default_factory=dict)
    summary: str = ""


class OCRTextBox(BaseModel):
    """Detected text region from an image."""
    text: str
    x: float
    y: float
    w: float = 0.0
    h: float = 0.0


# Regexes for network entity extraction
IP_CIDR_RE = re.compile(r"\b(\d{1,3}(?:\.\d{1,3}){3})/(\d{1,2})\b")
IP_ONLY_RE = re.compile(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b")
INTF_RE = re.compile(
    r"\b((?:GigabitEthernet|FastEthernet|TenGigabitEthernet|Ethernet|Serial|Loopback|Vlan|Gi|Fa|Te|Eth|Se|Lo|e|et)\s*\d+(?:/\d+)*(?:\.\d+)?)\b",
    re.IGNORECASE,
)
VLAN_RE = re.compile(r"\bvlan\s*(\d{1,4})\b", re.IGNORECASE)
DEVICE_NAME_RE = re.compile(
    r"\b((?:R|Router|SW|Switch|FW|Firewall|PC|VPC|Host|Server|SRV|Core|Dist|Access|Edge|ISP|Cloud|DHCP[-_]?R|WEB[-_]?SERVER|FILE[-_]?SERVER|CLIENT[-_]?PC)[-_]?\d*)\b",
    re.IGNORECASE,
)


def infer_role_from_label(label: str, style: str = "") -> Tuple[DeviceRole, float]:
    """Infer UNTM DeviceRole from a node label or Draw.io style string."""
    combined = f"{label} {style}".lower()
    if any(k in combined for k in ["firewall", "fw", "asa", "forti", "palo", "pfsense"]):
        return DeviceRole.FIREWALL, 0.95
    if any(k in combined for k in ["l3", "layer3", "core", "nexus", "nxos", "switch_l3"]):
        return DeviceRole.SWITCH_L3, 0.9
    if any(k in combined for k in ["switch", "sw", "viosl2", "l2"]):
        return DeviceRole.SWITCH_L2, 0.92
    if any(k in combined for k in ["router", "rtr", "vios", "csr", "isp", "edge"]) or re.match(r"^r\d+$", label.strip().lower()):
        return DeviceRole.ROUTER, 0.92
    if any(k in combined for k in ["server", "srv", "linux", "ubuntu", "docker"]):
        return DeviceRole.SERVER, 0.9
    if any(k in combined for k in ["pc", "host", "workstation", "laptop", "client", "vpcs"]):
        return DeviceRole.PC_HOST, 0.9
    if any(k in combined for k in ["cloud", "internet", "wan", "nat"]):
        return DeviceRole.CLOUD, 0.88
    return DeviceRole.UNKNOWN, 0.4


def normalize_interface_name(raw_if: str) -> str:
    """Normalize shorthand interface labels into canonical form."""
    s = raw_if.strip()
    s = re.sub(r"\s+", "", s)
    lower = s.lower()
    if lower.startswith("gi") and not lower.startswith("gigabit"):
        return "Gi" + s[2:]
    if lower.startswith("fa") and not lower.startswith("fast"):
        return "Fa" + s[2:]
    if lower.startswith("eth") and not lower.startswith("ethernet"):
        return "eth" + s[3:]
    return s


class TopologyUnderstandingEngine:
    """Interprets diagrams, Draw.io XML, PDFs, and written requirements into UNTM."""

    def parse_drawio_xml(self, xml_content: str, name: str = "Draw.io Imported Topology") -> TopologyInterpretationResult:
        """Parse Draw.io (.drawio / mxGraphModel) XML into UNTMTopology + ambiguities."""
        try:
            root = ET.fromstring(xml_content)
        except Exception as exc:
            raise ValueError(f"Invalid Draw.io XML content: {exc}") from exc

        cells = root.findall(".//mxCell")
        vertices: Dict[str, Dict[str, Any]] = {}
        edges: List[Dict[str, Any]] = []

        for cell in cells:
            cid = cell.get("id", "")
            value = re.sub(r"<[^>]+>", " ", cell.get("value", "") or "").strip()
            style = cell.get("style", "") or ""
            is_vertex = cell.get("vertex") == "1"
            is_edge = cell.get("edge") == "1" or (cell.get("source") and cell.get("target"))

            if is_vertex and cid not in ("0", "1"):
                geom = cell.find("mxGeometry")
                x = float(geom.get("x", 0)) if geom is not None and geom.get("x") else 0.0
                y = float(geom.get("y", 0)) if geom is not None and geom.get("y") else 0.0
                vertices[cid] = {"id": cid, "label": value or f"Node_{cid}", "style": style, "x": x, "y": y}
            elif is_edge:
                edges.append({
                    "id": cid,
                    "label": value,
                    "source": cell.get("source", ""),
                    "target": cell.get("target", ""),
                })

        devices: List[DeviceModel] = []
        cell_to_hostname: Dict[str, str] = {}
        used_names: set[str] = set()
        ambiguities: List[TopologyAmbiguity] = []

        for cid, v in vertices.items():
            raw_label = v["label"]
            # First token or line is typically the hostname
            first_line = raw_label.splitlines()[0].strip() if raw_label else f"Node_{cid}"
            hostname = re.sub(r"[^A-Za-z0-9_\-]", "_", first_line.split()[0]) or f"Node_{cid}"
            while hostname in used_names:
                hostname = f"{hostname}_{cid}"
            used_names.add(hostname)
            cell_to_hostname[cid] = hostname

            role, conf = infer_role_from_label(raw_label, v["style"])
            if role == DeviceRole.UNKNOWN:
                ambiguities.append(
                    TopologyAmbiguity(
                        id=f"amb_role_{hostname}",
                        category="ambiguous_role",
                        severity="warning",
                        description=f"Device '{hostname}' in Draw.io diagram has an unclear device role.",
                        question=f"What type of network device is '{hostname}' (router, switch_l2, switch_l3, firewall, pc_host, server)?",
                        proposed_interpretation="router",
                        affected_items=[hostname],
                    )
                )

            devices.append(
                DeviceModel(
                    id=hostname,
                    hostname=hostname,
                    device_role=role,
                    position=DevicePosition(x=v["x"], y=v["y"]),
                    interfaces=[],
                    detection_source="vision",
                    confidence_score=conf,
                )
            )

        dev_map = {d.id: d for d in devices}
        connections: List[ConnectionModel] = []
        link_idx = 1

        for idx, edge in enumerate(edges, start=1):
            src_cid = edge["source"]
            dst_cid = edge["target"]
            if src_cid not in cell_to_hostname or dst_cid not in cell_to_hostname:
                continue
            src_host = cell_to_hostname[src_cid]
            dst_host = cell_to_hostname[dst_cid]
            if src_host == dst_host:
                continue

            label = edge["label"]
            intfs = [normalize_interface_name(m.group(1)) for m in INTF_RE.finditer(label)]
            src_if = intfs[0] if len(intfs) >= 1 else f"Gi0/{len(dev_map[src_host].interfaces)}"
            dst_if = intfs[1] if len(intfs) >= 2 else f"Gi0/{len(dev_map[dst_host].interfaces)}"

            if len(intfs) < 2:
                ambiguities.append(
                    TopologyAmbiguity(
                        id=f"amb_intf_{link_idx}",
                        category="unclear_interface",
                        severity="warning",
                        description=f"Link between {src_host} and {dst_host} is missing explicit interface labels.",
                        question=f"Confirm interface names for link {src_host} <-> {dst_host}.",
                        proposed_interpretation=f"{src_host} {src_if} <-> {dst_host} {dst_if}",
                        affected_items=[src_host, dst_host],
                    )
                )

            # Extract any IP/CIDR on edge label
            ips = IP_CIDR_RE.findall(label)
            src_ip, src_plen = (ips[0][0], int(ips[0][1])) if len(ips) >= 1 else (None, None)
            dst_ip, dst_plen = (ips[1][0], int(ips[1][1])) if len(ips) >= 2 else (None, None)

            if not any(i.id == src_if for i in dev_map[src_host].interfaces):
                dev_map[src_host].interfaces.append(
                    InterfaceModel(
                        id=src_if,
                        name=src_if,
                        interface_type=infer_interface_type(src_if),
                        ipv4_address=src_ip,
                        ipv4_prefix_len=src_plen,
                    )
                )
            if not any(i.id == dst_if for i in dev_map[dst_host].interfaces):
                dev_map[dst_host].interfaces.append(
                    InterfaceModel(
                        id=dst_if,
                        name=dst_if,
                        interface_type=infer_interface_type(dst_if),
                        ipv4_address=dst_ip,
                        ipv4_prefix_len=dst_plen,
                    )
                )

            connections.append(
                ConnectionModel(
                    id=f"link_{link_idx}",
                    source_device_id=src_host,
                    source_interface=src_if,
                    destination_device_id=dst_host,
                    destination_interface=dst_if,
                    link_type=infer_link_type(src_if, dst_if),
                )
            )
            link_idx += 1

        topo = UNTMTopology(
            name=name,
            devices=devices,
            connections=connections,
            metadata={"source": "drawio"},
        )
        return self._finalize_result(topo, ambiguities, source_format="drawio")

    def parse_text_description(self, text: str, name: str = "Text-Derived Topology") -> TopologyInterpretationResult:
        """Extract devices, interfaces, IPs, links, VLANs, and routing requirements from written text."""
        devices_by_id: Dict[str, DeviceModel] = {}
        connections: List[ConnectionModel] = []
        ambiguities: List[TopologyAmbiguity] = []
        requirements: Dict[str, Any] = {"vlans": [], "routing_protocols": [], "services": []}

        def _ensure_device(dev_name: str) -> DeviceModel:
            clean = dev_name.strip()
            if clean not in devices_by_id:
                role, conf = infer_role_from_label(clean)
                devices_by_id[clean] = DeviceModel(
                    id=clean,
                    hostname=clean,
                    device_role=role,
                    interfaces=[],
                    detection_source="manual",
                    confidence_score=conf,
                )
            return devices_by_id[clean]

        # Extract global requirements (VLANs, OSPF/BGP/EIGRP/Static, DHCP/NAT/SSH)
        for v in VLAN_RE.findall(text):
            vid = int(v)
            if vid not in requirements["vlans"]:
                requirements["vlans"].append(vid)
        for proto in ("ospf", "bgp", "eigrp", "static"):
            if re.search(rf"\b{proto}\b", text, re.IGNORECASE):
                requirements["routing_protocols"].append(proto)
        for svc in ("dhcp", "nat", "ssh", "acl"):
            if re.search(rf"\b{svc}\b", text, re.IGNORECASE):
                requirements["services"].append(svc)

        # Process line-by-line for links and interface assignments
        link_idx = 1
        link_pat = re.compile(
            r"\b([A-Za-z0-9_\-]+)\s*(?:([A-Za-z]+\s*\d+(?:/\d+)*))?\s*(?:<->|<--|-->|->|--|to|connects?\s+to)\s*([A-Za-z0-9_\-]+)\s*(?:([A-Za-z]+\s*\d+(?:/\d+)*))?",
            re.IGNORECASE,
        )
        intf_assign_pat = re.compile(
            r"\b([A-Za-z0-9_\-]+)\s+((?:Gi|Fa|Te|Eth|Se|Lo|GigabitEthernet|FastEthernet|Ethernet|Loopback|Vlan)\s*\d+(?:/\d+)*(?:\.\d+)?)\s*(?:[:=]|ip)?\s*(\d{1,3}(?:\.\d{1,3}){3})(?:/(\d{1,2}))?",
            re.IGNORECASE,
        )

        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue

            # Check interface IP assignment
            m_if = intf_assign_pat.search(line)
            if m_if:
                d_name, if_raw, ip_addr, plen = m_if.groups()
                dev = _ensure_device(d_name)
                if_name = normalize_interface_name(if_raw)
                prefix = int(plen) if plen else 24
                if not plen:
                    ambiguities.append(
                        TopologyAmbiguity(
                            id=f"amb_mask_{d_name}_{if_name}",
                            category="missing_subnet_mask",
                            severity="warning",
                            description=f"IP {ip_addr} on {d_name} {if_name} has no explicit subnet mask.",
                            question=f"Confirm subnet mask / prefix length for {d_name} {if_name} ({ip_addr}).",
                            proposed_interpretation=f"{ip_addr}/24",
                            affected_items=[d_name, if_name],
                        )
                    )
                existing = next((i for i in dev.interfaces if i.id == if_name), None)
                if existing:
                    existing.ipv4_address = ip_addr
                    existing.ipv4_prefix_len = prefix
                else:
                    dev.interfaces.append(
                        InterfaceModel(
                            id=if_name,
                            name=if_name,
                            interface_type=infer_interface_type(if_name),
                            ipv4_address=ip_addr,
                            ipv4_prefix_len=prefix,
                        )
                    )

            # Check link specification
            m_link = link_pat.search(line)
            if m_link and not m_if:
                src_raw, src_if_raw, dst_raw, dst_if_raw = m_link.groups()
                # Filter out common English prepositions mistakenly matched
                if src_raw.lower() in ("connect", "link", "from", "between") or dst_raw.lower() in ("with", "and"):
                    continue
                src_dev = _ensure_device(src_raw)
                dst_dev = _ensure_device(dst_raw)
                if src_dev.id == dst_dev.id:
                    continue
                src_if = normalize_interface_name(src_if_raw) if src_if_raw else f"Gi0/{len(src_dev.interfaces)}"
                dst_if = normalize_interface_name(dst_if_raw) if dst_if_raw else f"Gi0/{len(dst_dev.interfaces)}"
                if not any(i.id == src_if for i in src_dev.interfaces):
                    src_dev.interfaces.append(InterfaceModel(id=src_if, name=src_if, interface_type=infer_interface_type(src_if)))
                if not any(i.id == dst_if for i in dst_dev.interfaces):
                    dst_dev.interfaces.append(InterfaceModel(id=dst_if, name=dst_if, interface_type=infer_interface_type(dst_if)))
                connections.append(
                    ConnectionModel(
                        id=f"link_{link_idx}",
                        source_device_id=src_dev.id,
                        source_interface=src_if,
                        destination_device_id=dst_dev.id,
                        destination_interface=dst_if,
                        link_type=infer_link_type(src_if, dst_if),
                    )
                )
                link_idx += 1

        # Catch standalone device mentions
        for match in DEVICE_NAME_RE.finditer(text):
            cand = match.group(1)
            if len(cand) >= 2 and any(c.isdigit() for c in cand):
                _ensure_device(cand)

        topo = UNTMTopology(
            name=name,
            devices=list(devices_by_id.values()),
            connections=connections,
            metadata={"source": "text", "requirements": requirements},
        )
        return self._finalize_result(topo, ambiguities, source_format="text", requirements=requirements)

    def parse_image(
        self,
        image_bytes: bytes,
        name: str = "Image-Derived Topology",
        ocr_fn: Optional[Callable[[bytes], List[OCRTextBox]]] = None,
        use_vision_llm: bool = True,
    ) -> TopologyInterpretationResult:
        """Interpret a topology screenshot/diagram using Vision-LLM (if configured) or OpenCV + OCR."""
        if use_vision_llm:
            vision_res = self._try_vision_llm(image_bytes, name=name)
            if vision_res is not None:
                return vision_res

        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError("Could not decode image bytes. Ensure PNG or JPEG format.")

        h_img, w_img = img.shape[:2]
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)
        edges = cv2.Canny(blurred, 50, 150)

        # 1. Detect candidate device node boxes via contours (RETR_LIST handles connected boxes+lines)
        contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        candidate_boxes: List[Tuple[int, int, int, int]] = []
        min_area = max(400, int((w_img * h_img) * 0.001))
        max_area = int((w_img * h_img) * 0.18)

        for cnt in contours:
            x, y, w, h = cv2.boundingRect(cnt)
            area = w * h
            aspect = w / float(h) if h > 0 else 0
            if min_area <= area <= max_area and 0.4 <= aspect <= 3.5:
                # Merge overlapping boxes
                if not any(abs(x - bx) < 25 and abs(y - by) < 25 for bx, by, _, _ in candidate_boxes):
                    candidate_boxes.append((x, y, w, h))

        # 2. Detect connecting lines via Probabilistic Hough Transform
        lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=40, minLineLength=30, maxLineGap=15)
        detected_lines: List[Tuple[int, int, int, int]] = []
        if lines is not None:
            for line in lines:
                coords = np.asarray(line).reshape(-1)
                if len(coords) >= 4:
                    detected_lines.append((int(coords[0]), int(coords[1]), int(coords[2]), int(coords[3])))

        # 3. Extract OCR text boxes if OCR provider supplied
        ocr_boxes: List[OCRTextBox] = ocr_fn(image_bytes) if ocr_fn else []
        ambiguities: List[TopologyAmbiguity] = []

        if not ocr_boxes and len(candidate_boxes) > 0:
            ambiguities.append(
                TopologyAmbiguity(
                    id="amb_no_ocr",
                    category="missing_labels",
                    severity="warning",
                    description=f"Detected {len(candidate_boxes)} visual device shapes, but no OCR text labels were extracted.",
                    question="Please confirm or label the detected devices and IP addresses.",
                    proposed_interpretation="Auto-named visual nodes Device_1..Device_N",
                )
            )

        devices: List[DeviceModel] = []
        box_to_hostname: Dict[int, str] = {}

        # Match OCR device names to visual boxes, or create devices from OCR names if boxes weren't closed contours
        for idx, (bx, by, bw, bh) in enumerate(candidate_boxes):
            cx, cy = bx + bw / 2.0, by + bh / 2.0
            matched_texts = [
                t.text for t in ocr_boxes
                if math.hypot((t.x + t.w / 2.0) - cx, (t.y + t.h / 2.0) - cy) <= max(bw, bh) * 1.2
            ]
            label = " ".join(matched_texts).strip() or f"Device_{idx + 1}"
            first_tok = re.sub(r"[^A-Za-z0-9_\-]", "_", label.split()[0])
            hostname = first_tok if first_tok not in box_to_hostname.values() else f"{first_tok}_{idx + 1}"
            box_to_hostname[idx] = hostname
            role, conf = infer_role_from_label(label)

            # Attach any IP/CIDR near this box
            intfs: List[InterfaceModel] = []
            for m in IP_CIDR_RE.finditer(label):
                if_id = f"Gi0/{len(intfs)}"
                intfs.append(InterfaceModel(id=if_id, name=if_id, ipv4_address=m.group(1), ipv4_prefix_len=int(m.group(2))))

            devices.append(
                DeviceModel(
                    id=hostname,
                    hostname=hostname,
                    device_role=role,
                    position=DevicePosition(x=float(cx), y=float(cy)),
                    interfaces=intfs,
                    detection_source="vision",
                    confidence_score=conf,
                )
            )

        # Fallback: if OCR found device names but visual contours missed them
        if not devices and ocr_boxes:
            combined_text = "\n".join(b.text for b in ocr_boxes)
            return self.parse_text_description(combined_text, name=name)

        # 4. Correlate Hough lines to endpoint boxes
        dev_map = {d.id: d for d in devices}
        connections: List[ConnectionModel] = []
        seen_pairs: set[Tuple[str, str]] = set()
        link_idx = 1

        def _nearest_box(px: float, py: float, max_dist: float = 80.0) -> Optional[int]:
            best_idx = None
            best_d = max_dist
            for i, (bx, by, bw, bh) in enumerate(candidate_boxes):
                # Distance to box center or boundary
                dx = max(bx - px, 0, px - (bx + bw))
                dy = max(by - py, 0, py - (by + bh))
                d = math.hypot(dx, dy)
                if d < best_d:
                    best_d = d
                    best_idx = i
            return best_idx

        for x1, y1, x2, y2 in detected_lines:
            b1 = _nearest_box(x1, y1)
            b2 = _nearest_box(x2, y2)
            if b1 is not None and b2 is not None and b1 != b2:
                h1, h2 = box_to_hostname[b1], box_to_hostname[b2]
                pair = tuple(sorted([h1, h2]))
                if pair not in seen_pairs:
                    seen_pairs.add(pair)
                    if1 = f"Gi0/{len(dev_map[h1].interfaces)}"
                    if2 = f"Gi0/{len(dev_map[h2].interfaces)}"
                    dev_map[h1].interfaces.append(InterfaceModel(id=if1, name=if1, interface_type=infer_interface_type(if1)))
                    dev_map[h2].interfaces.append(InterfaceModel(id=if2, name=if2, interface_type=infer_interface_type(if2)))
                    connections.append(
                        ConnectionModel(
                            id=f"link_{link_idx}",
                            source_device_id=h1,
                            source_interface=if1,
                            destination_device_id=h2,
                            destination_interface=if2,
                            link_type=infer_link_type(if1, if2),
                        )
                    )
                    link_idx += 1

        topo = UNTMTopology(
            name=name,
            devices=devices,
            connections=connections,
            metadata={"source": "image_vision", "image_size": f"{w_img}x{h_img}"},
        )
        # Also extract global protocol/service requirements from OCR text if present
        reqs: Dict[str, Any] = {"vlans": [], "routing_protocols": [], "services": []}
        if ocr_boxes:
            all_ocr = " ".join(b.text for b in ocr_boxes)
            for proto in ("ospf", "bgp", "eigrp", "static"):
                if re.search(rf"\b{proto}\b", all_ocr, re.IGNORECASE):
                    reqs["routing_protocols"].append(proto)
            for svc in ("lacp", "etherchannel", "stp", "ssh", "telnet", "http", "dhcp", "nat", "acl"):
                if re.search(rf"\b{svc}\b", all_ocr, re.IGNORECASE):
                    reqs["services"].append(svc)
        return self._finalize_result(topo, ambiguities, source_format="image", requirements=reqs)

    def _try_vision_llm(self, image_bytes: bytes, name: str) -> Optional[TopologyInterpretationResult]:
        """Attempt structured topology extraction via Gemini Vision API or local Ollama Vision."""
        gemini_key = os.getenv("GEMINI_API_KEY")
        ollama_model = os.getenv("OLLAMA_VISION_MODEL")
        if not gemini_key and not ollama_model:
            return None

        prompt = (
            "Extract the network topology from this diagram as strict JSON with keys: "
            "devices ([{id, role: router|switch_l2|switch_l3|firewall|pc_host|server, "
            "interfaces:[{name, ip_cidr}]}]), links ([{source, source_interface, destination, destination_interface}]), "
            "requirements ({routing_protocols:[], vlans:[], services:[], notes:string}), "
            "ambiguities ([{description, question, proposed_interpretation}]). Return JSON only."
        )
        b64 = base64.b64encode(image_bytes).decode("ascii")
        raw_json_str: Optional[str] = None

        try:
            if gemini_key:
                model = os.getenv("GEMINI_VISION_MODEL", "gemini-2.5-flash")
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
                resp = httpx.post(
                    url,
                    json={
                        "contents": [{"parts": [{"text": prompt}, {"inline_data": {"mime_type": "image/png", "data": b64}}]}],
                        "generationConfig": {"responseMimeType": "application/json"},
                    },
                    timeout=30.0,
                )
                if resp.status_code == 200:
                    cands = resp.json().get("candidates") or []
                    if cands:
                        raw_json_str = cands[0]["content"]["parts"][0]["text"]
            elif ollama_model:
                ollama_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
                resp = httpx.post(
                    f"{ollama_url}/api/generate",
                    json={"model": ollama_model, "prompt": prompt, "images": [b64], "format": "json", "stream": False},
                    timeout=45.0,
                )
                if resp.status_code == 200:
                    raw_json_str = resp.json().get("response")
        except Exception as exc:
            logger.debug("Vision-LLM extraction skipped/failed: %s", exc)
            return None

        if not raw_json_str:
            return None

        try:
            payload = json.loads(raw_json_str)
            devices: List[DeviceModel] = []
            for d in payload.get("devices", []):
                did = str(d.get("id") or "Device")
                role, _ = infer_role_from_label(str(d.get("role") or did))
                intfs: List[InterfaceModel] = []
                for inf in d.get("interfaces", []):
                    iname = str(inf.get("name") or f"Gi0/{len(intfs)}")
                    ip_cidr = inf.get("ip_cidr")
                    ip_addr, plen = (None, None)
                    if isinstance(ip_cidr, str) and "/" in ip_cidr:
                        ip_addr, p_str = ip_cidr.split("/", 1)
                        plen = int(p_str)
                    intfs.append(InterfaceModel(id=iname, name=iname, interface_type=infer_interface_type(iname), ipv4_address=ip_addr, ipv4_prefix_len=plen))
                devices.append(DeviceModel(id=did, hostname=did, device_role=role, interfaces=intfs, detection_source="vision", confidence_score=0.95))

            connections: List[ConnectionModel] = []
            for idx, lk in enumerate(payload.get("links", []), start=1):
                s_dev, s_if = str(lk.get("source")), str(lk.get("source_interface") or "Gi0/0")
                d_dev, d_if = str(lk.get("destination")), str(lk.get("destination_interface") or "Gi0/0")
                connections.append(ConnectionModel(id=f"link_{idx}", source_device_id=s_dev, source_interface=s_if, destination_device_id=d_dev, destination_interface=d_if, link_type=infer_link_type(s_if, d_if)))

            ambs = [
                TopologyAmbiguity(
                    id=f"amb_vis_{i}",
                    category="vision_clarification",
                    description=str(a.get("description", "")),
                    question=str(a.get("question", "")),
                    proposed_interpretation=str(a.get("proposed_interpretation", "")),
                )
                for i, a in enumerate(payload.get("ambiguities", []), start=1)
            ]
            topo = UNTMTopology(name=name, devices=devices, connections=connections, metadata={"source": "vision_llm"})
            return self._finalize_result(topo, ambs, source_format="vision_llm", requirements=payload.get("requirements") or {})
        except Exception as exc:
            logger.debug("Failed parsing Vision-LLM JSON: %s", exc)
            return None

    def parse_pdf_bytes(self, pdf_bytes: bytes, name: str = "PDF-Derived Topology") -> TopologyInterpretationResult:
        """Extract readable text blocks from a PDF document and interpret topology."""
        # Extract ASCII/UTF-8 text strings inside PDF content streams cleanly without external binary deps
        raw_text = pdf_bytes.decode("latin-1", errors="ignore")
        # Extract text inside parentheses (...) in PDF Tj/TJ operators or plain readable lines
        paren_strings = re.findall(r"\(([^()]{2,200})\)", raw_text)
        extracted = "\n".join(paren_strings) if paren_strings else raw_text
        res = self.parse_text_description(extracted, name=name)
        res.source_format = "pdf"
        return res

    def resolve_ambiguities(
        self,
        result: TopologyInterpretationResult,
        answers: Dict[str, str],
    ) -> TopologyInterpretationResult:
        """Apply user answers to ambiguities and update the normalized UNTMTopology."""
        dev_map = {d.id: d for d in result.topology.devices}
        for amb in result.ambiguities:
            if amb.id in answers:
                ans = answers[amb.id].strip()
                amb.user_answer = ans
                amb.resolved = True
                if amb.category == "ambiguous_role" and amb.affected_items:
                    target_id = amb.affected_items[0]
                    if target_id in dev_map:
                        role, _ = infer_role_from_label(ans)
                        if role != DeviceRole.UNKNOWN:
                            dev_map[target_id].device_role = role
                            dev_map[target_id].confidence_score = 1.0
                elif amb.category == "missing_subnet_mask" and len(amb.affected_items) >= 2:
                    d_id, if_id = amb.affected_items[0], amb.affected_items[1]
                    if d_id in dev_map:
                        for intf in dev_map[d_id].interfaces:
                            if intf.id == if_id:
                                m = IP_CIDR_RE.search(ans)
                                if m:
                                    intf.ipv4_address = m.group(1)
                                    intf.ipv4_prefix_len = int(m.group(2))
                                elif ans.lstrip("/").isdigit():
                                    intf.ipv4_prefix_len = int(ans.lstrip("/"))

        unresolved = [a for a in result.ambiguities if not a.resolved]
        result.needs_clarification = len(unresolved) > 0
        return result

    def _finalize_result(
        self,
        topo: UNTMTopology,
        ambiguities: List[TopologyAmbiguity],
        source_format: str,
        requirements: Optional[Dict[str, Any]] = None,
    ) -> TopologyInterpretationResult:
        # Check for isolated devices
        connected_devs = set()
        for c in topo.connections:
            connected_devs.add(c.source_device_id)
            connected_devs.add(c.destination_device_id)

        for d in topo.devices:
            if len(topo.devices) > 1 and d.id not in connected_devs:
                ambiguities.append(
                    TopologyAmbiguity(
                        id=f"amb_isolated_{d.id}",
                        category="unlinked_device",
                        severity="warning",
                        description=f"Device '{d.id}' has no detected network connections.",
                        question=f"Which device/interface does '{d.id}' connect to?",
                        proposed_interpretation="Leave standalone or connect to primary switch",
                        affected_items=[d.id],
                    )
                )

        avg_conf = sum(d.confidence_score for d in topo.devices) / len(topo.devices) if topo.devices else 0.0
        summary = (
            f"Extracted {len(topo.devices)} device(s) and {len(topo.connections)} link(s) "
            f"from {source_format} with {len(ambiguities)} item(s) flagged for review."
        )
        return TopologyInterpretationResult(
            topology=topo,
            ambiguities=ambiguities,
            needs_clarification=len(ambiguities) > 0,
            confidence=round(avg_conf, 2),
            source_format=source_format,
            extracted_requirements=requirements or {},
            summary=summary,
        )


topology_understanding_engine = TopologyUnderstandingEngine()
