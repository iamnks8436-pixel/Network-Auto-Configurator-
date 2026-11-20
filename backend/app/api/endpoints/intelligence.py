"""Topology Intelligence and Health Analysis Endpoints."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.project import Project
from app.schemas.untm import UNTMTopology
from app.schemas.intelligence import TopologyIntelligenceReport
from app.topology.validator import TopologyValidator
from app.topology.intelligence.analyzer import TopologyIntelligenceEngine
from app.core.logging import logger

router = APIRouter(tags=["Topology Intelligence"])


@router.post(
    "/projects/{project_id}/analyze",
    response_model=TopologyIntelligenceReport,
    status_code=status.HTTP_200_OK,
    summary="Analyze project topology for structural flaws, bottlenecks, and redundancy"
)
def analyze_project_topology(
    project_id: str,
    db: Session = Depends(get_db)
):
    """Analyze the currently stored project topology.
    
    1. Verifies the project exists.
    2. Loads persisted topology_data.
    3. Validates topology before analysis.
    4. Executes the NetworkX deterministic intelligence engine.
    5. Returns a structured intelligence report with health score and recommendations.
    """
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project with ID '{project_id}' not found"
        )

    # Handle missing or empty topology data
    if not project.topology_data or not project.topology_data.get("devices"):
        engine = TopologyIntelligenceEngine(
            UNTMTopology(name=project.name, devices=[], connections=[]),
            project_id=project.id
        )
        return engine.analyze()

    try:
        topo_model = UNTMTopology.model_validate(project.topology_data)
    except Exception as e:
        logger.warning(f"Project '{project_id}' contains invalid topology schema: {e}")
        # Run intelligence engine anyway with gracefully captured error finding
        engine = TopologyIntelligenceEngine(
            UNTMTopology(name=project.name, devices=[], connections=[]),
            project_id=project.id
        )
        report = engine.analyze()
        report.analysis_status = "invalid_topology"
        report.analysis_limitations.append(f"Topology schema validation error: {str(e)}")
        return report

    # Step 3: Validate topology before intelligence analysis
    validator = TopologyValidator(topo_model)
    val_result = validator.validate()

    # Step 4: Execute intelligence engine
    engine = TopologyIntelligenceEngine(topo_model, project_id=project.id)
    report = engine.analyze()

    # If structural validation errors exist, add note to limitations
    if not val_result.is_valid:
        report.analysis_limitations.insert(
            0,
            f"Pre-analysis validation detected {val_result.total_errors} critical structural schema error(s)."
        )

    return report


@router.post(
    "/topology/analyze",
    response_model=TopologyIntelligenceReport,
    status_code=status.HTTP_200_OK,
    summary="Analyze raw UNTM topology payload directly"
)
def analyze_raw_topology(
    payload: UNTMTopology
):
    """Analyze an in-memory / unsaved UNTM topology representation directly."""
    engine = TopologyIntelligenceEngine(payload, project_id=payload.id or "in_memory")
    return engine.analyze()

