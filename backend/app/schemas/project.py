"""Pydantic schemas for project endpoints."""
from datetime import datetime
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, ConfigDict, Field
from app.schemas.untm import UNTMTopology


class ProjectBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255, description="Project name")
    description: Optional[str] = Field(default=None, description="Project description")
    topology_type: str = Field(
        default="manual",
        description="Topology source: 'manual', 'screenshot', 'pnetlab', 'packet_tracer'"
    )


class ProjectCreate(ProjectBase):
    topology_data: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Initial UNTM topology or serialized canvas data"
    )


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    description: Optional[str] = None
    status: Optional[str] = None
    topology_type: Optional[str] = None
    device_count: Optional[int] = None
    connection_count: Optional[int] = None
    topology_data: Optional[Dict[str, Any]] = None


class ProjectResponse(ProjectBase):
    id: str
    status: str
    device_count: int
    connection_count: int
    topology_data: Optional[Dict[str, Any]] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ProjectSummary(BaseModel):
    total_projects: int
    uploaded_topologies: int
    detected_devices: int
    recent_projects: List[ProjectResponse]

