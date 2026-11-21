"""API endpoints for Autonomous Network Engineer Core & Intelligent Deployment Orchestrator."""
import os
import time
from typing import Dict, List, Any, Optional, Tuple
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.project import Project
from app.schemas.untm import UNTMTopology
from app.schemas.autonomous import (
    NetworkObjectiveRequest,
    InterpretedIntent,
    CapabilityAuditReport,
    NetworkDesign,
    DeploymentPlan,
    AutonomousDeploymentStatus,
    AutonomousDeploymentReport,
    AutonomyMode,
)
from app.services.intent_engine import intent_engine
from app.services.design_engine import design_engine
from app.services.configuration_compiler import configuration_compiler
from app.services.deployment_orchestrator import deployment_orchestrator
from app.integrations.packet_tracer.capability_registry import capability_registry
from app.integrations.packet_tracer.ptmp.client import PTMPClient
from app.integrations.packet_tracer.workspace import PacketTracerWorkspaceClient

router = APIRouter(prefix="/autonomous", tags=["Autonomous Network Engineer"])


def _get_project_topology(project_id: str, db: Session) -> Tuple[Project, UNTMTopology]:
    proj = db.query(Project).filter(Project.id == project_id).first()
    if not proj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project with ID '{project_id}' not found.",
        )
    topo_data = proj.topology_data or getattr(proj, "topology_json", None)
    if not topo_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Project has no persisted UNTM topology data. Please import a topology first.",
        )
    return proj, UNTMTopology(**topo_data)


@router.post("/interpret", response_model=InterpretedIntent)
def interpret_objective(
    req: NetworkObjectiveRequest,
    db: Session = Depends(get_db),
):
    """Interpret natural language or structured user objectives into formal network intent."""
    _, topo = _get_project_topology(req.project_id, db)
    return intent_engine.interpret_intent(
        project_id=req.project_id,
        objective_text=req.objective_text,
        topology=topo,
        explicit_protocols=req.target_protocols,
    )


@router.get("/capabilities/{project_id}", response_model=CapabilityAuditReport)
def audit_capabilities(
    project_id: str,
    db: Session = Depends(get_db),
):
    """Audit hardware capabilities and protocol support across all devices in a topology."""
    _, topo = _get_project_topology(project_id, db)
    # Default required features audit
    req_features = [
        capability_registry.get_device_capability(d.model or d.type).supported_features
        for d in topo.devices
    ]
    flattened = list({feat for sublist in req_features for feat in sublist})
    return capability_registry.audit_topology_capabilities(
        project_id=project_id,
        topology=topo,
        required_features=flattened,
    )


@router.post("/design", response_model=NetworkDesign)
def generate_design(
    req: NetworkObjectiveRequest,
    db: Session = Depends(get_db),
):
    """Generate complete network design specification (addressing, routing, switching)."""
    _, topo = _get_project_topology(req.project_id, db)
    intent = intent_engine.interpret_intent(
        project_id=req.project_id,
        objective_text=req.objective_text,
        topology=topo,
        explicit_protocols=req.target_protocols,
    )
    if not intent.is_deployable:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Conflicting network requirements: {'; '.join(intent.contradictions)}",
        )
    return design_engine.generate_design(req.project_id, intent, topo)


@router.post("/plan", response_model=DeploymentPlan)
def generate_deployment_plan(
    req: NetworkObjectiveRequest,
    db: Session = Depends(get_db),
):
    """Compile dependency-ordered deployment plan from user objective and topology."""
    _, topo = _get_project_topology(req.project_id, db)
    intent = intent_engine.interpret_intent(
        project_id=req.project_id,
        objective_text=req.objective_text,
        topology=topo,
        explicit_protocols=req.target_protocols,
    )
    if not intent.is_deployable:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Conflicting requirements: {'; '.join(intent.contradictions)}",
        )
    design = design_engine.generate_design(req.project_id, intent, topo)
    return configuration_compiler.compile_plan(
        project_id=req.project_id,
        design=design,
        topology=topo,
        autonomy_mode=req.autonomy_mode,
    )


@router.post("/deploy", response_model=AutonomousDeploymentStatus)
def start_deployment(
    req: NetworkObjectiveRequest,
    db: Session = Depends(get_db),
):
    """Launch autonomous network deployment pipeline (with intent, design, execution, verify, repair)."""
    try:
        return deployment_orchestrator.start_autonomous_deployment(req, db)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/status/{deployment_id}", response_model=AutonomousDeploymentStatus)
def get_deployment_status(deployment_id: str):
    """Query live execution status and stage progress."""
    st = deployment_orchestrator.get_status(deployment_id)
    if not st:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Deployment with ID '{deployment_id}' not found.",
        )
    return st


@router.get("/logs/{deployment_id}", response_model=List[str])
def get_deployment_logs(deployment_id: str):
    """Query execution logs for a deployment."""
    st = deployment_orchestrator.get_status(deployment_id)
    if not st:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Deployment with ID '{deployment_id}' not found.",
        )
    return st.logs


@router.post("/approve/{deployment_id}")
def approve_deployment(deployment_id: str):
    """Grant approval for deployment paused at AWAITING_APPROVAL."""
    ok = deployment_orchestrator.approve_deployment(deployment_id)
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Deployment is not currently awaiting approval or does not exist.",
        )
    return {"status": "APPROVED", "deployment_id": deployment_id}


@router.post("/cancel/{deployment_id}")
def cancel_deployment(deployment_id: str):
    """Cancel a running deployment."""
    ok = deployment_orchestrator.cancel_deployment(deployment_id)
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Deployment with ID '{deployment_id}' not found.",
        )
    return {"status": "CANCELLED", "deployment_id": deployment_id}


@router.get("/report/{deployment_id}", response_model=AutonomousDeploymentReport)
def get_deployment_report(deployment_id: str):
    """Retrieve final comprehensive deployment report."""
    rep = deployment_orchestrator.get_report(deployment_id)
    if not rep:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Report for deployment ID '{deployment_id}' not found or deployment still running.",
        )
    return rep


@router.post("/save-project/{project_id}")
def save_packet_tracer_project(
    project_id: str,
    db: Session = Depends(get_db),
):
    """Directly save current Packet Tracer canvas to a verified .pkt file via PTMP."""
    proj, _ = _get_project_topology(project_id, db)

    client = PTMPClient()
    if not client.connect():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to establish authenticated PTMP connection to Packet Tracer.",
        )

    save_dir = os.path.abspath("scratch/deployments")
    os.makedirs(save_dir, exist_ok=True)
    pkt_file = os.path.join(save_dir, f"{project_id}_{int(time.time())}.pkt")

    ws = PacketTracerWorkspaceClient(client)
    ok, err = ws.save_project_as(pkt_file)
    client.disconnect()

    if not ok or not os.path.isfile(pkt_file):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to save Packet Tracer project: {err}",
        )

    return {
        "status": "SAVED",
        "project_id": project_id,
        "file_path": pkt_file,
        "file_size_bytes": os.path.getsize(pkt_file),
    }
