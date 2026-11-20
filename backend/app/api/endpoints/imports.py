"""Topology Import Endpoints."""
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.schemas.import_schema import ImportTopologyResponse
from app.services.import_service import import_pnetlab_file

router = APIRouter(tags=["Topology Imports"])


@router.post(
    "/projects/{project_id}/uploads/{upload_id}/import",
    response_model=ImportTopologyResponse,
    status_code=status.HTTP_200_OK,
    summary="Import uploaded PNETLab (.unl) topology into project"
)
def import_project_upload(
    project_id: str,
    upload_id: str,
    overwrite: bool = Query(True, description="Overwrite existing project topology if already present"),
    db: Session = Depends(get_db)
):
    """Safely parse an uploaded .unl file, validate its structure with NetworkX,
    and persist the resulting UNTM topology into the project.
    """
    return import_pnetlab_file(
        project_id=project_id,
        upload_id=upload_id,
        db=db,
        overwrite=overwrite
    )

