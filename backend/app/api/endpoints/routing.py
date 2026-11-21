"""API Endpoints for Advanced Cisco Routing Protocol Automation Engine."""
from typing import Dict, List, Optional, Any
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from app.core.logging import logger
from app.db.database import get_db
from app.models.project import Project
from app.schemas.untm import UNTMTopology
from app.schemas.routing import (
    RoutingProtocolType,
    RoutingTopologyPlan,
    RoutingOperationalState,
)
from app.services.intent_engine import intent_engine
from app.services.design_engine import design_engine
from app.services.routing_engine import routing_engine
from app.services.routing_verification import routing_verification_engine
from app.services.configuration_compiler import configuration_compiler
from app.integrations.packet_tracer.ptmp.client import PTMPClient
from app.integrations.packet_tracer.workspace import PacketTracerWorkspaceClient
from app.integrations.packet_tracer.terminal_line_client import TerminalLineClient


router = APIRouter(prefix="/routing", tags=["Routing Protocol Automation"])


class RoutingPlanRequest(BaseModel):
    project_id: str
    protocol: RoutingProtocolType = Field(default=RoutingProtocolType.STATIC)
    enable_floating_backup: bool = Field(default=True)
    floating_distance: int = Field(default=200, ge=2, le=255)
    enable_passive_interfaces: bool = Field(default=True)


class RoutingVerifyRequest(BaseModel):
    project_id: str
    protocol: Optional[RoutingProtocolType] = None


class RoutingApplyRequest(BaseModel):
    project_id: str
    protocol: RoutingProtocolType = Field(default=RoutingProtocolType.STATIC)
    enable_floating_backup: bool = Field(default=True)
    floating_distance: int = Field(default=200)


def _get_project_topology(project_id: str, db: Session) -> tuple[Project, UNTMTopology]:
    project = db.query(Project).filter(Project.id == project_id).first()
    topo_data = getattr(project, "topology_data", None) if project else None
    if not project or not topo_data:
        raise HTTPException(status_code=404, detail="Project or UNTM topology not found.")
    return project, UNTMTopology(**topo_data)


@router.post("/plan", response_model=RoutingTopologyPlan)
def generate_routing_plan(
    req: RoutingPlanRequest,
    db: Session = Depends(get_db),
):
    """Synthesize complete multi-router routing plan with primary and backup paths."""
    project, topo = _get_project_topology(req.project_id, db)
    intent = intent_engine.interpret_intent(
        project_id=req.project_id,
        objective_text=f"Deploy {req.protocol.value} routing",
        topology=topo,
        explicit_protocols=[req.protocol.value],
    )
    design = design_engine.generate_design(req.project_id, intent, topo)

    plan = routing_engine.design_routing_plan(
        project_id=req.project_id,
        topology=topo,
        design=design,
        primary_protocol=req.protocol,
        enable_floating_backup=req.enable_floating_backup,
        floating_distance=req.floating_distance,
        enable_passive_interfaces=req.enable_passive_interfaces,
    )
    return plan


@router.post("/verify", response_model=List[RoutingOperationalState])
def verify_live_routing(
    req: RoutingVerifyRequest,
    db: Session = Depends(get_db),
):
    """Interrogate running Cisco routers via PTMP CLI and inspect RIB, protocols, and neighbors."""
    project, topo = _get_project_topology(req.project_id, db)

    client = PTMPClient()
    if not client.connect():
        raise HTTPException(status_code=503, detail="Unable to establish authenticated PTMP connection to Packet Tracer.")

    ws = PacketTracerWorkspaceClient(client)
    terminal = TerminalLineClient(client, ws)

    results: List[RoutingOperationalState] = []
    routers = [d for d in topo.devices if d.type == "router"]

    for r in routers:
        r_name = r.hostname or r.name or str(r.id)
        state = routing_verification_engine.inspect_device_routing(
            device_name=r_name,
            terminal=terminal,
            expected_protocol=req.protocol.value if req.protocol else "STATIC",
        )
        results.append(state)

    client.disconnect()
    return results


@router.post("/apply")
def apply_routing_plan(
    req: RoutingApplyRequest,
    db: Session = Depends(get_db),
):
    """Compile and apply routing configuration to routers in Packet Tracer."""
    project, topo = _get_project_topology(req.project_id, db)

    client = PTMPClient()
    if not client.connect():
        raise HTTPException(status_code=503, detail="Unable to establish authenticated PTMP connection to Packet Tracer.")

    intent = intent_engine.interpret_intent(
        project_id=req.project_id,
        objective_text=f"Deploy {req.protocol.value} routing",
        topology=topo,
        explicit_protocols=[req.protocol.value],
    )
    design = design_engine.generate_design(req.project_id, intent, topo)
    plan = configuration_compiler.compile_deployment_plan(design, topo)

    ws = PacketTracerWorkspaceClient(client)
    terminal = TerminalLineClient(client, ws)

    # Filter routing operations
    routing_ops = [
        op for op in plan.operations
        if op.technology.value in ("STATIC_ROUTING", "OSPF", "EIGRP", "RIP")
    ]

    applied_count = 0
    errors: List[str] = []

    for op in routing_ops:
        try:
            for cmd in op.commands:
                terminal.execute_command(op.device_name, cmd, timeout=5.0)
            applied_count += 1
        except Exception as e:
            errors.append(f"Failed configuring {op.device_name}: {e}")

    client.disconnect()

    return {
        "status": "SUCCESS" if not errors else "PARTIAL",
        "protocol": req.protocol.value,
        "operations_applied": applied_count,
        "total_operations": len(routing_ops),
        "errors": errors,
    }
