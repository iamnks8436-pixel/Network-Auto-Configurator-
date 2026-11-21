"""Network Intent Engine for Autonomous Network Engineer.

Converts natural language or structured user objectives into formal, validated
network specifications and execution requirements.
"""
import re
import uuid
from typing import List, Dict, Any, Optional
from app.schemas.autonomous import (
    InterpretedIntent,
    InterpretedObjective,
    TechnologyFeature,
)
from app.schemas.untm import UNTMTopology
from app.integrations.packet_tracer.capability_registry import capability_registry


class IntentEngine:
    """Interprets and validates network requirements into structured objectives."""

    def interpret_intent(
        self,
        project_id: str,
        objective_text: str,
        topology: Optional[UNTMTopology] = None,
        explicit_protocols: Optional[List[str]] = None,
    ) -> InterpretedIntent:
        """Parse natural language or structured prompt into a comprehensive InterpretedIntent."""
        text = objective_text.strip()
        lower = text.lower()

        detected_protocols: List[str] = []
        required_caps: List[TechnologyFeature] = []
        objectives: List[InterpretedObjective] = []
        missing_requirements: List[str] = []
        contradictions: List[str] = []

        # 1. Detect Routing Protocols
        has_ospf = "ospf" in lower or (explicit_protocols and "ospf" in [p.lower() for p in explicit_protocols])
        has_eigrp = "eigrp" in lower or (explicit_protocols and "eigrp" in [p.lower() for p in explicit_protocols])
        has_rip = "rip" in lower or (explicit_protocols and "rip" in [p.lower() for p in explicit_protocols])
        has_static = "static" in lower or "default route" in lower or "gateway" in lower

        # Default to static routing if no routing protocol specified
        if not (has_ospf or has_eigrp or has_rip or has_static):
            has_static = True

        if has_ospf:
            detected_protocols.append("OSPF")
            required_caps.append(TechnologyFeature.OSPF)
            area_match = re.search(r"area\s+(\d+)", lower)
            area_id = area_match.group(1) if area_match else "0"
            objectives.append(
                InterpretedObjective(
                    objective_id=f"obj-{uuid.uuid4().hex[:8]}",
                    category="ROUTING",
                    description=f"Configure OSPF dynamic routing in Area {area_id} across router interconnects",
                    parameters={"protocol": "OSPF", "area": area_id, "process_id": 1},
                    prerequisites=["INTERFACE_IP_ADDRESSING"],
                )
            )

        if has_eigrp:
            detected_protocols.append("EIGRP")
            required_caps.append(TechnologyFeature.EIGRP)
            as_match = re.search(r"as\s+(\d+)", lower)
            as_num = int(as_match.group(1)) if as_match else 100
            objectives.append(
                InterpretedObjective(
                    objective_id=f"obj-{uuid.uuid4().hex[:8]}",
                    category="ROUTING",
                    description=f"Configure EIGRP routing in Autonomous System {as_num}",
                    parameters={"protocol": "EIGRP", "as_number": as_num},
                    prerequisites=["INTERFACE_IP_ADDRESSING"],
                )
            )

        if has_rip:
            detected_protocols.append("RIP")
            required_caps.append(TechnologyFeature.RIP)
            objectives.append(
                InterpretedObjective(
                    objective_id=f"obj-{uuid.uuid4().hex[:8]}",
                    category="ROUTING",
                    description="Configure RIPv2 dynamic routing with no auto-summary",
                    parameters={"protocol": "RIP", "version": 2},
                    prerequisites=["INTERFACE_IP_ADDRESSING"],
                )
            )

        if has_static or not detected_protocols:
            detected_protocols.append("STATIC")
            required_caps.append(TechnologyFeature.STATIC_ROUTING)
            objectives.append(
                InterpretedObjective(
                    objective_id=f"obj-{uuid.uuid4().hex[:8]}",
                    category="ROUTING",
                    description="Configure deterministic static routing and default gateway paths across all devices",
                    parameters={"protocol": "STATIC"},
                    prerequisites=["INTERFACE_IP_ADDRESSING"],
                )
            )

        # 2. Detect Switching / VLANs
        if "vlan" in lower:
            required_caps.append(TechnologyFeature.VLAN)
            vlan_matches = re.findall(r"vlan\s+(\d+)", lower)
            vlan_ids = [int(v) for v in vlan_matches] if vlan_matches else [10, 20]
            objectives.append(
                InterpretedObjective(
                    objective_id=f"obj-{uuid.uuid4().hex[:8]}",
                    category="SWITCHING",
                    description=f"Segment local switch infrastructure into VLANs {vlan_ids}",
                    parameters={"vlans": vlan_ids},
                    prerequisites=["SWITCH_PROVISIONING"],
                )
            )

        # 3. Detect Spanning Tree / Rapid PVST+
        if "pvst" in lower or "rapid" in lower or "spanning" in lower:
            required_caps.append(TechnologyFeature.RAPID_PVST)
            objectives.append(
                InterpretedObjective(
                    objective_id=f"obj-{uuid.uuid4().hex[:8]}",
                    category="SWITCHING",
                    description="Configure Rapid PVST+ loop prevention on switches",
                    parameters={"mode": "rapid-pvst"},
                    prerequisites=["SWITCH_PROVISIONING"],
                )
            )

        # 4. Detect Security / ACLs
        if "acl" in lower or "block" in lower or "prevent" in lower or "access-list" in lower:
            required_caps.append(TechnologyFeature.ACL)
            objectives.append(
                InterpretedObjective(
                    objective_id=f"obj-{uuid.uuid4().hex[:8]}",
                    category="SECURITY",
                    description="Deploy Access Control Lists to enforce network security policies",
                    parameters={"type": "standard_or_extended"},
                    prerequisites=["ROUTING_ESTABLISHED"],
                )
            )

        # 5. Detect DHCP
        if "dhcp" in lower:
            required_caps.append(TechnologyFeature.DHCP)
            objectives.append(
                InterpretedObjective(
                    objective_id=f"obj-{uuid.uuid4().hex[:8]}",
                    category="ADDRESSING",
                    description="Configure DHCP server pool for dynamic endpoint addressing",
                    parameters={"lease_days": 1},
                    prerequisites=["INTERFACE_IP_ADDRESSING"],
                )
            )

        # 6. Base Connectivity Objective (Always Included)
        objectives.append(
            InterpretedObjective(
                objective_id=f"obj-{uuid.uuid4().hex[:8]}",
                category="CONNECTIVITY",
                description="Establish end-to-end IP reachability across all active devices and links",
                parameters={"scope": "all_pairs", "target_pass_rate": 100.0},
                prerequisites=["ROUTING_ESTABLISHED"],
            )
        )

        # 7. Topology Cross-Validation & Contradiction Detection
        if topology:
            router_count = sum(1 for d in topology.devices if d.type == "router")
            switch_count = sum(1 for d in topology.devices if d.type == "switch")
            host_count = sum(1 for d in topology.devices if d.type in ("pc", "server"))

            if (has_ospf or has_eigrp or has_rip) and router_count < 2:
                contradictions.append(
                    f"Dynamic routing ({detected_protocols[0]}) requested, but topology only has {router_count} router(s)."
                )

            if TechnologyFeature.VLAN in required_caps and switch_count == 0:
                contradictions.append("VLAN configuration requested, but topology contains no switches.")

            if router_count == 0 and host_count > 0:
                missing_requirements.append(
                    "Topology has end hosts but no router/gateway device. Inter-subnet routing will not be possible."
                )

        primary_goal = f"Deploy and verify {', '.join(detected_protocols)} network configuration with end-to-end reachability"
        is_deployable = len(contradictions) == 0

        return InterpretedIntent(
            project_id=project_id,
            raw_prompt=objective_text,
            primary_goal=primary_goal,
            detected_protocols=detected_protocols,
            objectives=objectives,
            required_capabilities=list(set(required_caps)),
            missing_requirements=missing_requirements,
            contradictions=contradictions,
            is_deployable=is_deployable,
        )


intent_engine = IntentEngine()

