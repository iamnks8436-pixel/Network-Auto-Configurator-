"""Autonomous Repair Engine for Autonomous Network Engineer.

Generates safe, non-destructive, bounded corrective actions to remediate confirmed
diagnostic findings and executes permitted fixes within safety thresholds.
"""
import uuid
import re
from typing import List, Dict, Any, Optional
from app.core.logging import logger
from app.schemas.autonomous import (
    DiagnosticFinding,
    RepairAction,
    NetworkDesign,
)
from app.integrations.packet_tracer.terminal_line_client import TerminalLineClient


FORBIDDEN_COMMANDS = [
    r"no\s+spanning-tree",
    r"no\s+ip\s+access-group",
    r"no\s+access-list",
    r"write\s+erase",
    r"erase\s+startup-config",
    r"reload",
    r"format",
    r"delete",
]


class RepairEngine:
    """Manages generation, safety validation, and bounded execution of corrective network actions."""

    def plan_repairs(
        self,
        findings: List[DiagnosticFinding],
        design: NetworkDesign,
        attempt_number: int = 1,
        max_attempts: int = 2,
    ) -> List[RepairAction]:
        """Generate safe, targeted repair actions for confirmed faults."""
        if attempt_number > max_attempts:
            logger.warning(
                f"Repair attempt {attempt_number} exceeds maximum allowed attempts ({max_attempts}). Skipping repair."
            )
            return []

        actions: List[RepairAction] = []

        for f in findings:
            # Only generate automated repairs for confirmed causes or high-confidence hypotheses
            if not f.is_confirmed and f.confidence_percent < 90.0:
                continue

            target = f.target_device
            cmds: List[str] = []
            desc = ""

            if f.failed_objective == "INTERFACE_STATUS_UP":
                # Find the down interface name from evidence
                match = re.search(r"Interface\s+([A-Za-z0-9/]+)", f.evidence)
                if match:
                    iface = match.group(1)
                    cmds = [
                        "configure terminal",
                        f"interface {iface}",
                        "no shutdown",
                        "end",
                        "write memory",
                    ]
                    desc = f"Bring interface {iface} administratively up on {target}"

            elif f.failed_objective == "ROUTING_TABLE_POPULATION":
                # Re-apply static routes for target router
                dev_routes = [
                    r for r in design.routing.static_routes if r.get("device_id") == target or r.get("device_name") == target
                ]
                if dev_routes:
                    cmds = ["configure terminal"]
                    for r in dev_routes:
                        cmds.append(f"ip route {r['destination_network']} {r['netmask']} {r['next_hop']}")
                    cmds.extend(["end", "write memory"])
                    desc = f"Re-apply static routing table on {target}"

            if cmds:
                # Safety check
                is_safe = self.is_safe_repair(cmds)
                actions.append(
                    RepairAction(
                        repair_id=f"rep-{uuid.uuid4().hex[:8]}",
                        attempt_number=attempt_number,
                        target_device=target,
                        finding_id=f.finding_id,
                        commands=cmds,
                        description=desc,
                        is_safe=is_safe,
                        status="PENDING",
                    )
                )

        return actions

    def is_safe_repair(self, commands: List[str]) -> bool:
        """Verify that proposed repair commands do not contain destructive or security-weakening directives."""
        for cmd in commands:
            cmd_lower = cmd.strip().lower()
            for pattern in FORBIDDEN_COMMANDS:
                if re.search(pattern, cmd_lower):
                    logger.error(f"Proposed repair command '{cmd}' matched forbidden pattern '{pattern}'. Flagged unsafe.")
                    return False
        return True

    def execute_repair(
        self,
        action: RepairAction,
        terminal: TerminalLineClient,
    ) -> bool:
        """Execute validated repair action via Cisco CLI."""
        if not action.is_safe:
            action.status = "FAILED"
            action.result_message = "Rejected: proposed repair contains unsafe or destructive commands."
            return False

        logger.info(f"Executing repair action {action.repair_id} on {action.target_device}: {action.description}")
        action.status = "EXECUTING"

        try:
            for cmd in action.commands:
                terminal.execute_command(action.target_device, cmd, timeout=5.0)

            action.status = "SUCCESSFUL"
            action.result_message = f"Successfully executed {len(action.commands)} corrective commands."
            return True
        except Exception as e:
            action.status = "FAILED"
            action.result_message = f"Execution failed: {e}"
            logger.error(f"Repair execution failed on {action.target_device}: {e}")
            return False


repair_engine = RepairEngine()

