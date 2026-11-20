"""Schemas for Topology Import Engine."""
from typing import List, Optional
from pydantic import BaseModel, Field

from app.schemas.untm import UNTMTopology
from app.topology.validator import ValidationResult


class ImportTopologyResponse(BaseModel):
    """Structured response returned when an uploaded topology is imported."""
    status: str = Field(description="Import status: 'success', 'warning', or 'error'")
    project_id: str = Field(description="ID of the target project")
    upload_id: str = Field(description="ID of the imported upload file")
    device_count: int = Field(description="Number of network devices parsed")
    connection_count: int = Field(description="Number of network connections reconstructed")
    topology: UNTMTopology = Field(description="Full Universal Network Topology Model")
    validation_result: ValidationResult = Field(description="Validation results from TopologyValidator")
    warnings: List[str] = Field(default_factory=list, description="Parser and import warnings")
    unsupported_features: List[str] = Field(default_factory=list, description="Unsupported XML structures or tags encountered")

