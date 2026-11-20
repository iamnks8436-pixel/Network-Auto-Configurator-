"""Uploads API endpoints for Task 02 File Upload and Import Engine."""
from typing import List
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, status
from sqlalchemy.orm import Session
from sqlalchemy import desc
from app.db.database import get_db
from app.models.project import Project
from app.models.upload import Upload
from app.schemas.upload import UploadResponse
from app.services.upload_service import process_and_store_upload, delete_stored_file

router = APIRouter(tags=["Uploads"])


@router.post(
    "/projects/{project_id}/uploads",
    response_model=UploadResponse,
    status_code=status.HTTP_201_CREATED
)
async def upload_project_file(
    project_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    """Upload a network topology file (.png, .jpg, .jpeg, .unl, .pkt) and associate it with a project."""
    # Verify project exists
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project with ID '{project_id}' not found"
        )

    # Process, validate, sanitize, and persist file locally
    clean_filename, storage_path, ext, mime_type, file_size = await process_and_store_upload(file)

    upload_record = Upload(
        project_id=project_id,
        original_filename=clean_filename,
        storage_path=storage_path,
        file_extension=ext,
        mime_type=mime_type,
        file_size=file_size,
        status="stored"
    )

    db.add(upload_record)
    db.commit()
    db.refresh(upload_record)

    return upload_record


@router.get(
    "/projects/{project_id}/uploads",
    response_model=List[UploadResponse]
)
def list_project_uploads(
    project_id: str,
    db: Session = Depends(get_db)
):
    """List all topology uploads associated with a specific project."""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project with ID '{project_id}' not found"
        )

    uploads = (
        db.query(Upload)
        .filter(Upload.project_id == project_id)
        .order_by(desc(Upload.created_at))
        .all()
    )
    return uploads


@router.get(
    "/uploads/{upload_id}",
    response_model=UploadResponse
)
def get_upload_metadata(
    upload_id: str,
    db: Session = Depends(get_db)
):
    """Retrieve metadata for a specific uploaded file."""
    upload = db.query(Upload).filter(Upload.id == upload_id).first()
    if not upload:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Upload with ID '{upload_id}' not found"
        )
    return upload


@router.delete(
    "/uploads/{upload_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
def delete_upload(
    upload_id: str,
    db: Session = Depends(get_db)
):
    """Delete an upload record and safely remove its underlying stored file from disk."""
    upload = db.query(Upload).filter(Upload.id == upload_id).first()
    if not upload:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Upload with ID '{upload_id}' not found"
        )

    # Safely remove the stored file from disk
    delete_stored_file(upload.storage_path)

    # Remove database record
    db.delete(upload)
    db.commit()
    return None

