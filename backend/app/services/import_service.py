"""Import Service for converting uploaded topology files into UNTM."""
from pathlib import Path
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.project import Project
from app.models.upload import Upload
from app.core.config import settings
from app.importers.pnetlab_parser import PNETLabParser, MAX_XML_SIZE_BYTES
from app.topology.validator import TopologyValidator
from app.schemas.import_schema import ImportTopologyResponse
from app.core.logging import logger


def import_pnetlab_file(
    project_id: str,
    upload_id: str,
    db: Session,
    overwrite: bool = True
) -> ImportTopologyResponse:
    """Import and parse an uploaded PNETLab .unl file, validate the topology,
    and persist the UNTM data to the target project.
    """
    # 1. Look up target project
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project with ID '{project_id}' not found"
        )

    # 2. Look up target upload
    upload = db.query(Upload).filter(Upload.id == upload_id).first()
    if not upload:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Upload with ID '{upload_id}' not found"
        )

    # 3. Cross-project protection
    if upload.project_id != project_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Upload '{upload_id}' does not belong to project '{project_id}'"
        )

    # 4. Enforce .unl format for PNETLab import
    norm_ext = upload.file_extension.lower().lstrip(".")
    if norm_ext != "unl":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot import file with extension '{upload.file_extension}'. Only .unl files are supported for PNETLab import."
        )

    # 5. Verify physical file exists on local storage
    filename = Path(upload.storage_path).name
    storage_root = Path(settings.STORAGE_DIR).resolve()
    target_path = (storage_root / filename).resolve()
    if not target_path.is_file():
        # Fallback to direct path in case it was stored as full path
        fallback = Path(upload.storage_path).resolve()
        if fallback.is_file():
            target_path = fallback
        else:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Stored file for upload '{upload_id}' was not found on local disk."
            )

    # 6. Overwrite protection
    has_existing_topology = (project.device_count > 0) or (project.topology_data is not None)
    if has_existing_topology and not overwrite:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Project already contains topology data. Set overwrite=True to replace existing topology."
        )

    # 7. Read content safely
    try:
        xml_bytes = target_path.read_bytes()
    except Exception as e:
        logger.error(f"Failed to read file at {target_path}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to read uploaded file: {str(e)}"
        )

    if len(xml_bytes) > MAX_XML_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File exceeds maximum allowed size ({MAX_XML_SIZE_BYTES // (1024*1024)} MB)"
        )

    # 8. Parse PNETLab XML into UNTM
    try:
        parse_result = PNETLabParser.parse(xml_bytes, topology_name=project.name)
    except ValueError as e:
        logger.warning(f"Failed to parse PNETLab file {upload.original_filename}: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"PNETLab XML Parsing Error: {str(e)}"
        )
    except Exception as e:
        logger.error(f"Unexpected error parsing PNETLab XML: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal error processing PNETLab XML: {str(e)}"
        )

    # 9. Deterministic validation with TopologyValidator
    validator = TopologyValidator(parse_result.topology)
    val_result = validator.validate()

    # 10. Persist into Project record
    project.topology_data = parse_result.topology.model_dump(mode="json")
    project.device_count = len(parse_result.topology.devices)
    project.connection_count = len(parse_result.topology.connections)
    project.topology_type = "pnetlab"
    project.status = "recognized" if val_result.is_valid else "draft"

    upload.status = "imported" if val_result.is_valid else "imported_with_warnings"

    db.commit()
    db.refresh(project)
    db.refresh(upload)

    logger.info(
        f"Imported PNETLab topology into project {project.id}: {project.device_count} devices, {project.connection_count} links"
    )

    import_status = "success" if (val_result.is_valid and not parse_result.warnings) else "warning"

    return ImportTopologyResponse(
        status=import_status,
        project_id=project.id,
        upload_id=upload.id,
        device_count=project.device_count,
        connection_count=project.connection_count,
        topology=parse_result.topology,
        validation_result=val_result,
        warnings=parse_result.warnings,
        unsupported_features=parse_result.unsupported_features,
    )
