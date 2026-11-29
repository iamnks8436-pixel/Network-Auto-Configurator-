"""Tests for Phase 14.0 & 14.1 — Topology Understanding & Normalization Engine."""
import cv2
import numpy as np
import pytest

from app.topology.understanding import (
    OCRTextBox,
    TopologyUnderstandingEngine,
)
from app.schemas.untm import DeviceRole

engine = TopologyUnderstandingEngine()


def test_01_parse_drawio_xml():
    """Verify Draw.io XML parsing extracts devices, roles, positions, interfaces, IPs, and links."""
    drawio = """<mxfile><diagram><mxGraphModel><root>
      <mxCell id="0"/>
      <mxCell id="1" parent="0"/>
      <mxCell id="2" value="R1" style="shape=mxgraph.cisco.routers.router;" vertex="1" parent="1">
        <mxGeometry x="100" y="100" width="60" height="60" as="geometry"/>
      </mxCell>
      <mxCell id="3" value="SW1" style="shape=mxgraph.cisco.switches.layer_2_switch;" vertex="1" parent="1">
        <mxGeometry x="300" y="100" width="60" height="60" as="geometry"/>
      </mxCell>
      <mxCell id="4" value="Gi0/0 192.168.10.1/24 - Gi0/1" edge="1" parent="1" source="2" target="3">
        <mxGeometry relative="1" as="geometry"/>
      </mxCell>
    </root></mxGraphModel></diagram></mxfile>"""

    res = engine.parse_drawio_xml(drawio)
    assert len(res.topology.devices) == 2
    assert len(res.topology.connections) == 1
    by_id = {d.id: d for d in res.topology.devices}
    assert by_id["R1"].device_role == DeviceRole.ROUTER
    assert by_id["SW1"].device_role == DeviceRole.SWITCH_L2
    assert by_id["R1"].interfaces[0].ipv4_address == "192.168.10.1"
    assert by_id["R1"].interfaces[0].ipv4_prefix_len == 24
    assert res.needs_clarification is False


def test_02_parse_text_description_and_ambiguity_resolution():
    """Verify text extraction captures devices, links, IPs, routing, and resolves missing subnet mask ambiguity."""
    desc = """
    R1 Gi0/0 10.1.1.1
    R1 Gi0/0 <-> SW1 Gi0/1
    SW1 Gi0/2 <-> PC1 eth0
    Configure OSPF area 0 and VLAN 10, VLAN 20 with DHCP.
    """
    res = engine.parse_text_description(desc)
    assert len(res.topology.devices) == 3
    assert len(res.topology.connections) == 2
    assert "ospf" in res.extracted_requirements["routing_protocols"]
    assert 10 in res.extracted_requirements["vlans"]
    assert 20 in res.extracted_requirements["vlans"]

    # Missing subnet mask on 10.1.1.1 should flag an ambiguity
    assert res.needs_clarification is True
    mask_amb = next(a for a in res.ambiguities if a.category == "missing_subnet_mask")

    resolved = engine.resolve_ambiguities(res, {mask_amb.id: "10.1.1.1/30"})
    r1 = next(d for d in resolved.topology.devices if d.id == "R1")
    gi0 = next(i for i in r1.interfaces if i.id == "Gi0/0")
    assert gi0.ipv4_prefix_len == 30
    assert resolved.needs_clarification is False


def test_03_parse_image_opencv_shapes_lines_and_ocr():
    """Verify OpenCV detects two visual device rectangles connected by a line and correlates OCR labels."""
    canvas = np.full((300, 500, 3), 255, dtype=np.uint8)
    # Draw two boxes and a connecting line
    cv2.rectangle(canvas, (50, 100), (130, 180), (0, 0, 0), 3)
    cv2.rectangle(canvas, (350, 100), (430, 180), (0, 0, 0), 3)
    cv2.line(canvas, (130, 140), (350, 140), (0, 0, 0), 3)

    ok, encoded = cv2.imencode(".png", canvas)
    assert ok

    def mock_ocr(_bytes: bytes):
        return [
            OCRTextBox(text="R1 192.168.1.1/24", x=60, y=130, w=50, h=20),
            OCRTextBox(text="R2 192.168.1.2/24", x=360, y=130, w=50, h=20),
        ]

    res = engine.parse_image(encoded.tobytes(), ocr_fn=mock_ocr)
    assert len(res.topology.devices) == 2
    assert len(res.topology.connections) == 1
    ids = {d.id for d in res.topology.devices}
    assert ids == {"R1", "R2"}


def test_04_parse_pdf_bytes():
    """Verify PDF text stream extraction feeds into topology understanding."""
    fake_pdf = b"%PDF-1.4\n(R1 Gi0/0 192.168.50.1/24)\n(R1 Gi0/0 <-> R2 Gi0/0)\n%%EOF"
    res = engine.parse_pdf_bytes(fake_pdf)
    assert res.source_format == "pdf"
    assert len(res.topology.devices) == 2
    assert len(res.topology.connections) == 1


def test_05_vision_llm_mock_extraction(monkeypatch):
    """Verify Vision-LLM JSON extraction normalizes devices, links, and ambiguities."""
    from unittest.mock import MagicMock
    import json
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {
                            "text": json.dumps({
                                "devices": [
                                    {"id": "R1", "role": "router", "interfaces": [{"name": "Gi0/0", "ip_cidr": "10.0.0.1/30"}]},
                                    {"id": "R2", "role": "router", "interfaces": [{"name": "Gi0/0", "ip_cidr": "10.0.0.2/30"}]},
                                ],
                                "links": [{"source": "R1", "source_interface": "Gi0/0", "destination": "R2", "destination_interface": "Gi0/0"}],
                                "requirements": {"routing_protocols": ["ospf"], "vlans": [], "services": []},
                                "ambiguities": [],
                            })
                        }
                    ]
                }
            }
        ]
    }
    monkeypatch.setattr("httpx.post", lambda *a, **kw: mock_resp)
    res = engine.parse_image(b"fake_png_bytes", name="VisionTest")
    assert res.source_format == "vision_llm"
    assert len(res.topology.devices) == 2
    assert len(res.topology.connections) == 1


