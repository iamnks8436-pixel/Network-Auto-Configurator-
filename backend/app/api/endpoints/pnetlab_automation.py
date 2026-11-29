"""FastAPI endpoints for Phase 14 PNETLab Autonomous Topology Understanding & Orchestration."""
import threading
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field

from app.api.endpoints.pnetlab import get_pnetlab_api_client
from app.services.pnetlab_orchestrator import (
    PNETLabAutonomousRun,
    pnetlab_orchestrator,
)
from app.topology.ocr import windows_ocr_extract
from app.topology.understanding import (
    TopologyInterpretationResult,
    topology_understanding_engine,
)
from app.schemas.untm import UNTMTopology

router = APIRouter(prefix="/pnetlab/automation", tags=["PNETLab Autonomous Automation"])


class InterpretTextRequest(BaseModel):
    text: str = Field(..., min_length=1)
    name: str = "Text-Derived Topology"


class StartAutomationRequest(BaseModel):
    topology: UNTMTopology
    lab_name: str = Field(..., min_length=1)
    lab_folder: str = "/"
    objective_text: str = "Configure interface IPs and routing"
    require_approval: bool = True


class ClarificationRequest(BaseModel):
    answers: Dict[str, str]
    objective_text: str = "Configure interface IPs and routing"
    require_approval: bool = True


@router.post("/interpret/text", response_model=TopologyInterpretationResult)
def interpret_text_topology(request: InterpretTextRequest) -> TopologyInterpretationResult:
    """Extract normalized UNTM topology and ambiguities from written requirements."""
    return topology_understanding_engine.parse_text_description(request.text, name=request.name)


@router.post("/interpret/upload", response_model=TopologyInterpretationResult)
async def interpret_uploaded_topology(
    file: UploadFile = File(...),
    name: str = Form(default="Uploaded Topology"),
) -> TopologyInterpretationResult:
    """Interpret uploaded Draw.io XML, PNG/JPEG image, or PDF topology document."""
    raw = await file.read()
    fname = (file.filename or "").lower()
    if fname.endswith((".drawio", ".xml")):
        return topology_understanding_engine.parse_drawio_xml(raw.decode("utf-8", errors="replace"), name=name)
    if fname.endswith(".pdf"):
        return topology_understanding_engine.parse_pdf_bytes(raw, name=name)
    if fname.endswith((".png", ".jpg", ".jpeg", ".bmp")):
        return topology_understanding_engine.parse_image(raw, name=name, ocr_fn=windows_ocr_extract)
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Unsupported file type. Upload .drawio, .xml, .png, .jpg, or .pdf.",
    )


@router.post("/runs/start", response_model=PNETLabAutonomousRun)
def start_automation_run(request: StartAutomationRequest) -> PNETLabAutonomousRun:
    """Start an autonomous PNETLab deployment run from a normalized UNTM topology."""
    client = get_pnetlab_api_client()
    return pnetlab_orchestrator.start_from_topology(
        topology=request.topology,
        lab_name=request.lab_name,
        objective_text=request.objective_text,
        pnetlab_client=client,
        lab_folder=request.lab_folder,
        require_approval=request.require_approval,
    )


@router.post("/runs/{run_id}/clarify", response_model=PNETLabAutonomousRun)
def clarify_automation_run(run_id: str, request: ClarificationRequest) -> PNETLabAutonomousRun:
    """Supply user answers to topology ambiguities and resume workflow."""
    client = get_pnetlab_api_client()
    try:
        return pnetlab_orchestrator.submit_clarification(
            run_id=run_id,
            answers=request.answers,
            objective_text=request.objective_text,
            pnetlab_client=client,
            require_approval=request.require_approval,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post("/runs/{run_id}/approve", response_model=PNETLabAutonomousRun)
def approve_and_execute_run(
    run_id: str,
    background: bool = Query(default=False, description="Run deployment in background thread for live UI polling"),
) -> PNETLabAutonomousRun:
    """Approve deployment plan and execute provisioning, cabling, config push, and validation."""
    client = get_pnetlab_api_client()
    run = pnetlab_orchestrator.get_run(run_id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Run '{run_id}' not found")
    if background:
        if not client.is_authenticated:
            return pnetlab_orchestrator.execute_approved_deployment(run_id, client)
        threading.Thread(
            target=pnetlab_orchestrator.execute_approved_deployment,
            args=(run_id, client),
            daemon=True,
        ).start()
        return run
    try:
        return pnetlab_orchestrator.execute_approved_deployment(run_id, client)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.get("/runs", response_model=List[PNETLabAutonomousRun])
def list_automation_runs() -> List[PNETLabAutonomousRun]:
    """List all PNETLab autonomous deployment runs and history."""
    return pnetlab_orchestrator.list_runs()


@router.get("/runs/{run_id}", response_model=PNETLabAutonomousRun)
def get_automation_run(run_id: str) -> PNETLabAutonomousRun:
    """Retrieve status, validation matrix, and recovery audit for a specific run."""
    run = pnetlab_orchestrator.get_run(run_id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Run '{run_id}' not found")
    return run

