"""Pydantic schemas for file upload endpoints."""
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class UploadResponse(BaseModel):
    id: str = Field(description="Unique upload identifier")
    project_id: str = Field(description="Associated project ID")
    original_filename: str = Field(description="Original client filename")
    file_extension: str = Field(description="File extension without dot, e.g. 'png'")
    mime_type: str = Field(description="Detected MIME type")
    file_size: int = Field(description="File size in bytes")
    created_at: datetime = Field(description="Timestamp of upload")
    status: str = Field(description="Processing status, e.g. 'stored'")

    model_config = ConfigDict(from_attributes=True)

