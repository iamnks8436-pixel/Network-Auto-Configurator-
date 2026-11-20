"""Upload service: handles file validation, storage, sanitization, and cleanup."""
import os
import uuid
from pathlib import Path
from typing import Tuple
from fastapi import HTTPException, UploadFile, status
from app.core.config import settings
from app.core.logging import logger

# Magic byte signatures for content validation
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
JPEG_MAGIC = b"\xff\xd8\xff"


def sanitize_filename(filename: str) -> str:
    """Sanitize user-provided filename to prevent path traversal and strip dangerous characters."""
    if not filename:
        return "unnamed_upload"
    # Take basename only to strip any directory traversal attempts (e.g., ../../etc/passwd)
    clean_name = Path(filename).name
    # Strip null bytes and non-printable characters
    clean_name = clean_name.replace("\x00", "").strip()
    return clean_name or "unnamed_upload"


def validate_file_extension(filename: str) -> str:
    """Validate that the file extension is explicitly allowed. Returns lowercase extension without dot."""
    if "." not in filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File has no extension. Allowed extensions: " + ", ".join(sorted(settings.ALLOWED_EXTENSIONS))
        )
    ext = filename.rsplit(".", 1)[-1].lower()
    if ext not in settings.ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file extension '.{ext}'. Allowed formats: {', '.join(sorted(settings.ALLOWED_EXTENSIONS))}"
        )
    return ext


def validate_file_content(content: bytes, ext: str) -> str:
    """Validate file content matches its declared format and return detected MIME type."""
    if len(content) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Empty files cannot be uploaded (0 bytes)"
        )

    if ext == "png":
        if not content.startswith(PNG_MAGIC):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File content does not match a valid PNG image format"
            )
        return "image/png"

    elif ext in ("jpg", "jpeg"):
        if not content.startswith(JPEG_MAGIC):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File content does not match a valid JPEG image format"
            )
        return "image/jpeg"

    elif ext == "unl":
        # PNETLab UNL files are XML-based lab descriptors
        try:
            head = content[:200].decode("utf-8", errors="ignore").strip()
            if not (head.startswith("<?xml") or head.startswith("<lab") or "<" in head):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="File content does not match a valid PNETLab (.unl) XML format"
                )
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File content does not match a valid PNETLab (.unl) XML format"
            )
        return "application/xml"

    elif ext == "pkt":
        # Cisco Packet Tracer file (.pkt) is a binary container format
        return "application/octet-stream"

    return "application/octet-stream"


async def process_and_store_upload(upload_file: UploadFile) -> Tuple[str, str, str, str, int]:
    """Read, validate, sanitize, and persist an uploaded file.
    
    Returns:
        (original_filename, internal_storage_path, file_extension, mime_type, file_size)
    """
    raw_filename = upload_file.filename or "upload"
    clean_filename = sanitize_filename(raw_filename)
    ext = validate_file_extension(clean_filename)

    # Read file content safely with size limit enforcement
    content = await upload_file.read()
    file_size = len(content)

    if file_size > settings.MAX_UPLOAD_SIZE_BYTES:
        max_mb = settings.MAX_UPLOAD_SIZE_BYTES // (1024 * 1024)
        status_code = getattr(status, "HTTP_413_CONTENT_TOO_LARGE", 413)
        raise HTTPException(
            status_code=status_code,
            detail=f"Uploaded file exceeds the maximum allowed size of {max_mb} MB (got {file_size / (1024 * 1024):.2f} MB)"
        )

    mime_type = validate_file_content(content, ext)

    # Generate a cryptographically unique internal storage filename
    unique_id = uuid.uuid4().hex
    internal_filename = f"{unique_id}.{ext}"

    # Path traversal protection: resolve storage directory and verify target remains inside
    storage_root = Path(settings.STORAGE_DIR).resolve()
    target_path = (storage_root / internal_filename).resolve()

    if not str(target_path).startswith(str(storage_root)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Security violation: Path traversal detected"
        )

    # Write file locally
    try:
        with open(target_path, "wb") as f:
            f.write(content)
    except Exception as e:
        logger.error(f"Failed to write upload to disk: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to persist uploaded file to storage"
        )

    # Store relative internal path rather than exposing absolute filesystem paths
    relative_storage_path = f"storage/uploads/{internal_filename}"
    logger.info(f"Stored file '{clean_filename}' as '{internal_filename}' ({file_size} bytes, type: {mime_type})")

    return clean_filename, relative_storage_path, ext, mime_type, file_size


def delete_stored_file(relative_or_internal_path: str) -> bool:
    """Safely delete a stored file from disk using relative storage identifier."""
    if not relative_or_internal_path:
        return False

    filename = Path(relative_or_internal_path).name
    storage_root = Path(settings.STORAGE_DIR).resolve()
    target_path = (storage_root / filename).resolve()

    # Safety check: target must be inside storage directory
    if not str(target_path).startswith(str(storage_root)):
        logger.warning(f"Prevented unsafe file deletion attempt: {target_path}")
        return False

    try:
        if target_path.exists():
            target_path.unlink()
            logger.info(f"Deleted stored file: {filename}")
            return True
    except Exception as e:
        logger.error(f"Error deleting file '{filename}': {e}")
        return False

    return False
