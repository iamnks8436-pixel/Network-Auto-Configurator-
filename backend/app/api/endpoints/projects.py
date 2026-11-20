"""Projects API endpoints."""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import desc, func
from app.db.database import get_db
from app.models.project import Project
from app.models.upload import Upload
from app.schemas.project import ProjectCreate, ProjectResponse, ProjectUpdate, ProjectSummary
from app.services.upload_service import delete_stored_file
from app.core.logging import logger

router = APIRouter(prefix="/projects", tags=["Projects"])


@router.get("/summary/dashboard", response_model=ProjectSummary)
def get_dashboard_summary(db: Session = Depends(get_db)):
    """Retrieve statistical summary for the dashboard:
    - Total projects
    - Uploaded topologies
    - Detected devices
    - Recent projects
    """
    total_projects = db.query(func.count(Project.id)).scalar() or 0
    # Count total uploaded files or projects with topology uploads
    total_uploads = db.query(func.count(Upload.id)).scalar() or 0
    uploaded_projects = db.query(func.count(Project.id)).filter(
        Project.topology_type.in_(["screenshot", "pnetlab", "packet_tracer"])
    ).scalar() or 0
    uploaded_topologies = max(total_uploads, uploaded_projects)
    
    detected_devices = db.query(func.sum(Project.device_count)).scalar() or 0
    recent_projects = (
        db.query(Project)
        .order_by(desc(Project.updated_at))
        .limit(5)
        .all()
    )

    return ProjectSummary(
        total_projects=total_projects,
        uploaded_topologies=uploaded_topologies,
        detected_devices=int(detected_devices),
        recent_projects=recent_projects
    )


@router.get("", response_model=List[ProjectResponse])
def get_projects(
    skip: int = 0,
    limit: int = 50,
    topology_type: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Retrieve all projects, optionally filtered by topology type."""
    query = db.query(Project)
    if topology_type:
        query = query.filter(Project.topology_type == topology_type)
    projects = query.order_by(desc(Project.updated_at)).offset(skip).limit(limit).all()
    return projects


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)):
    """Create a new network project."""
    # Compute initial device/connection counts if topology_data exists
    device_count = 0
    connection_count = 0
    if payload.topology_data:
        devices = payload.topology_data.get("devices", [])
        connections = payload.topology_data.get("connections", [])
        device_count = len(devices)
        connection_count = len(connections)

    db_project = Project(
        name=payload.name,
        description=payload.description,
        topology_type=payload.topology_type,
        status="draft",
        device_count=device_count,
        connection_count=connection_count,
        topology_data=payload.topology_data,
    )
    db.add(db_project)
    db.commit()
    db.refresh(db_project)
    logger.info(f"Created project: {db_project.name} (id: {db_project.id})")
    return db_project


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(project_id: str, db: Session = Depends(get_db)):
    """Retrieve details for a specific project."""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project with ID '{project_id}' not found"
        )
    return project


@router.put("/{project_id}", response_model=ProjectResponse)
def update_project(project_id: str, payload: ProjectUpdate, db: Session = Depends(get_db)):
    """Update project details or topology data."""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project with ID '{project_id}' not found"
        )

    update_data = payload.model_dump(exclude_unset=True)

    # Automatically recount devices and connections if topology_data is updated
    if "topology_data" in update_data and update_data["topology_data"] is not None:
        devices = update_data["topology_data"].get("devices", [])
        connections = update_data["topology_data"].get("connections", [])
        update_data["device_count"] = len(devices)
        update_data["connection_count"] = len(connections)

    for field, value in update_data.items():
        setattr(project, field, value)

    db.commit()
    db.refresh(project)
    return project


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: str, db: Session = Depends(get_db)):
    """Delete a project and safely clean up all associated stored files."""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project with ID '{project_id}' not found"
        )

    # Explicitly delete all associated stored files from disk and database
    uploads = db.query(Upload).filter(Upload.project_id == project_id).all()
    for upload in uploads:
        delete_stored_file(upload.storage_path)
        db.delete(upload)

    db.delete(project)
    db.commit()
    return None
