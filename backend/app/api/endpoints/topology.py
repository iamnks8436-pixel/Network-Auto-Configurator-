"""Topology API endpoints including validation."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.models.project import Project
from app.schemas.untm import UNTMTopology
from app.topology.validator import validate_topology, ValidationResult

router = APIRouter(tags=["Topology"])


@router.post("/topology/validate", response_model=ValidationResult)
def validate_topology_payload(payload: UNTMTopology):
    """Validate a raw UNTM topology representation and return detailed errors/warnings."""
    return validate_topology(payload)


@router.get("/projects/{project_id}/validate", response_model=ValidationResult)
def validate_project_topology(project_id: str, db: Session = Depends(get_db)):
    """Validate the stored topology of an existing project."""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project with ID '{project_id}' not found"
        )

    if not project.topology_data:
        # Return empty valid topology result
        empty_topo = UNTMTopology(name=project.name)
        return validate_topology(empty_topo)

    return validate_topology(project.topology_data)

