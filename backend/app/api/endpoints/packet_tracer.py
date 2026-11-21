"""FastAPI endpoints for Cisco Packet Tracer 9.0.0 integration bridge."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.core.logging import logger
from app.integrations.packet_tracer import packet_tracer_bridge
from app.integrations.packet_tracer.ptmp.exceptions import PTMPError
from app.schemas.packet_tracer import (
    PacketTracerStatusResponse,
    PacketTracerLaunchRequest,
    PacketTracerLaunchResponse,
    PacketTracerTerminateRequest,
    PacketTracerTerminateResponse,
    PacketTracerCatalogResponse,
    PTMPIpcConnectRequest,
    PTMPIpcStatusResponse,
    PTMPIpcDisconnectResponse,
    PTMPRegistrationStatusResponse,
    PTMPRegistrationGenerateRequest,
    PTMPDeviceBuildPreviewResponse,
    PTMPDeviceBuildRequest,
    PTMPDeviceBuildStatusResponse,
    PTMPDeviceBuildCancelResponse,
    PTMPLinkBuildPreviewResponse,
    PTMPLinkBuildRequest,
    PTMPLinkBuildStatusResponse,
    PTMPLinkBuildCancelResponse,
    PTMPConfigPreviewResponse,
    PTMPConfigApplyRequest,
    PTMPConfigStatusResponse,
    PTMPConfigCancelResponse,
)

router = APIRouter(prefix="/packet-tracer", tags=["Packet Tracer Integration"])


@router.get("/status", response_model=PacketTracerStatusResponse)
def get_packet_tracer_status() -> PacketTracerStatusResponse:
    """Retrieve Cisco Packet Tracer installation status, process execution state, and IPC readiness."""
    try:
        return packet_tracer_bridge.get_status()
    except Exception as e:
        logger.error(f"Error querying Packet Tracer status: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to query Packet Tracer bridge status: {str(e)}",
        )


@router.post("/launch", response_model=PacketTracerLaunchResponse)
def launch_packet_tracer(request: PacketTracerLaunchRequest) -> PacketTracerLaunchResponse:
    """Safely spawn a local Cisco Packet Tracer 9.0.0 process."""
    try:
        response = packet_tracer_bridge.launch(request)
        if not response.success and "not found" in response.message.lower():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=response.message,
            )
        return response
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error launching Packet Tracer: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to spawn Packet Tracer process: {str(e)}",
        )


@router.post("/terminate", response_model=PacketTracerTerminateResponse)
def terminate_packet_tracer(request: PacketTracerTerminateRequest) -> PacketTracerTerminateResponse:
    """Safely terminate a running Packet Tracer instance."""
    try:
        return packet_tracer_bridge.terminate(request)
    except Exception as e:
        logger.error(f"Error terminating Packet Tracer: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to terminate Packet Tracer process: {str(e)}",
        )


@router.get("/catalog", response_model=PacketTracerCatalogResponse)
def get_packet_tracer_device_catalog() -> PacketTracerCatalogResponse:
    """Retrieve catalog of verified Packet Tracer supported hardware models, ports, and cable types."""
    try:
        return packet_tracer_bridge.get_catalog()
    except Exception as e:
        logger.error(f"Error fetching Packet Tracer device catalog: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve device catalog: {str(e)}",
        )


@router.get("/ipc/status", response_model=PTMPIpcStatusResponse)
def get_ptmp_ipc_status() -> PTMPIpcStatusResponse:
    """Retrieve current state and diagnostic information for the PTMP IPC session."""
    try:
        return packet_tracer_bridge.get_ipc_status()
    except Exception as e:
        logger.error(f"Error retrieving PTMP IPC status: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to query PTMP IPC status: {str(e)}",
        )


@router.post("/ipc/connect", response_model=PTMPIpcStatusResponse)
def connect_ptmp_ipc(request: PTMPIpcConnectRequest) -> PTMPIpcStatusResponse:
    """Initiate genuine PTMP handshake (negotiation, authentication challenge-response) with Packet Tracer."""
    try:
        return packet_tracer_bridge.connect_ipc(request)
    except Exception as e:
        logger.error(f"Error initiating PTMP IPC handshake: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to execute PTMP IPC handshake: {str(e)}",
        )


@router.post("/ipc/disconnect", response_model=PTMPIpcDisconnectResponse)
def disconnect_ptmp_ipc() -> PTMPIpcDisconnectResponse:
    """Safely terminate the active PTMP IPC session."""
    try:
        return packet_tracer_bridge.disconnect_ipc()
    except Exception as e:
        logger.error(f"Error disconnecting PTMP IPC: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to disconnect PTMP IPC: {str(e)}",
        )


@router.get("/registration/status", response_model=PTMPRegistrationStatusResponse)
def get_packet_tracer_registration_status() -> PTMPRegistrationStatusResponse:
    """Retrieve Cisco Packet Tracer ExApp metadata and registration (.pta) status."""
    try:
        return packet_tracer_bridge.get_registration_status()
    except Exception as e:
        logger.error(f"Error retrieving Packet Tracer registration status: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve registration status: {str(e)}",
        )


@router.post("/registration/generate", response_model=PTMPRegistrationStatusResponse)
def generate_packet_tracer_registration(
    request: PTMPRegistrationGenerateRequest = PTMPRegistrationGenerateRequest(),
) -> PTMPRegistrationStatusResponse:
    """Generate PKCS #12 certificate, build official Cisco cepMetaDoc, and sign .pta ExApp bundle using meta.exe."""
    try:
        return packet_tracer_bridge.generate_registration(request)
    except FileNotFoundError as e:
        logger.error(f"Required utility or directory not found for registration: {e}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )
    except Exception as e:
        logger.error(f"Failed to generate Packet Tracer registration package: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Registration generation failed: {str(e)}",
        )


@router.get("/projects/{project_id}/build/preview", response_model=PTMPDeviceBuildPreviewResponse)
def preview_device_build(
    project_id: str,
    db: Session = Depends(get_db),
) -> PTMPDeviceBuildPreviewResponse:
    """Preview Packet Tracer device creation plan for a project."""
    try:
        return packet_tracer_bridge.preview_device_build(project_id=project_id, db=db)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND if "not found" in str(e).lower() else status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except Exception as e:
        logger.error(f"Error previewing device build for project {project_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate build preview: {str(e)}",
        )


@router.post("/projects/{project_id}/build/devices", response_model=PTMPDeviceBuildStatusResponse)
def execute_device_build(
    project_id: str,
    request: PTMPDeviceBuildRequest = PTMPDeviceBuildRequest(),
    db: Session = Depends(get_db),
) -> PTMPDeviceBuildStatusResponse:
    """Execute device creation for a project in Packet Tracer."""
    try:
        return packet_tracer_bridge.execute_device_build(project_id=project_id, req=request, db=db)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND if "not found" in str(e).lower() else status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except PTMPError as e:
        logger.warning(f"PTMP IPC error during device build: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(e),
        )
    except Exception as e:
        logger.error(f"Error executing device build for project {project_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to execute device build: {str(e)}",
        )


@router.get("/projects/{project_id}/build/status", response_model=PTMPDeviceBuildStatusResponse)
def get_device_build_status(
    project_id: str,
    db: Session = Depends(get_db),
) -> PTMPDeviceBuildStatusResponse:
    """Retrieve device build status and mappings for a project."""
    try:
        return packet_tracer_bridge.get_device_build_status(project_id=project_id, db=db)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )
    except Exception as e:
        logger.error(f"Error retrieving device build status for project {project_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to query device build status: {str(e)}",
        )


@router.post("/projects/{project_id}/build/cancel", response_model=PTMPDeviceBuildCancelResponse)
def cancel_device_build(project_id: str) -> PTMPDeviceBuildCancelResponse:
    """Request cancellation of an active device build."""
    try:
        return packet_tracer_bridge.cancel_device_build(project_id=project_id)
    except Exception as e:
        logger.error(f"Error cancelling device build for project {project_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to cancel device build: {str(e)}",
        )


@router.get("/projects/{project_id}/build/links/preview", response_model=PTMPLinkBuildPreviewResponse)
def preview_link_build(
    project_id: str,
    db: Session = Depends(get_db),
) -> PTMPLinkBuildPreviewResponse:
    """Preview Packet Tracer cable and link creation plan for a project."""
    try:
        return packet_tracer_bridge.preview_link_build(project_id=project_id, db=db)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND if "not found" in str(e).lower() else status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except Exception as e:
        logger.error(f"Error previewing link build for project {project_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate link build preview: {str(e)}",
        )


@router.post("/projects/{project_id}/build/links", response_model=PTMPLinkBuildStatusResponse)
def execute_link_build(
    project_id: str,
    request: PTMPLinkBuildRequest = PTMPLinkBuildRequest(),
    db: Session = Depends(get_db),
) -> PTMPLinkBuildStatusResponse:
    """Execute cable and link creation for a project in Packet Tracer."""
    try:
        return packet_tracer_bridge.execute_link_build(project_id=project_id, req=request, db=db)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND if "not found" in str(e).lower() else status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except PTMPError as e:
        logger.warning(f"PTMP IPC error during link build: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(e),
        )
    except Exception as e:
        logger.error(f"Error executing link build for project {project_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to execute link build: {str(e)}",
        )


@router.get("/projects/{project_id}/build/links/status", response_model=PTMPLinkBuildStatusResponse)
def get_link_build_status(
    project_id: str,
    db: Session = Depends(get_db),
) -> PTMPLinkBuildStatusResponse:
    """Retrieve link build status and mappings for a project."""
    try:
        return packet_tracer_bridge.get_link_build_status(project_id=project_id, db=db)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )
    except Exception as e:
        logger.error(f"Error retrieving link build status for project {project_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to query link build status: {str(e)}",
        )


@router.post("/projects/{project_id}/build/links/cancel", response_model=PTMPLinkBuildCancelResponse)
def cancel_link_build(project_id: str) -> PTMPLinkBuildCancelResponse:
    """Request cancellation of an active link build."""
    try:
        return packet_tracer_bridge.cancel_link_build(project_id=project_id)
    except Exception as e:
        logger.error(f"Error cancelling link build for project {project_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to cancel link build: {str(e)}",
        )


# ==============================================================================
# TASK 10: Automatic Network Configuration Endpoints
# ==============================================================================

@router.post("/projects/{project_id}/configure/preview", response_model=PTMPConfigPreviewResponse)
def preview_configuration(
    project_id: str,
    req: PTMPConfigApplyRequest = PTMPConfigApplyRequest(),
    db: Session = Depends(get_db),
) -> PTMPConfigPreviewResponse:
    """Generate preview of network configuration commands and addressing plan."""
    try:
        return packet_tracer_bridge.preview_configuration(
            project_id=project_id,
            db=db,
            generate_missing_addressing=req.generate_missing_addressing,
            save_to_startup=req.save_to_startup,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        logger.error(f"Error generating configuration preview for project {project_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate configuration preview: {str(e)}",
        )


@router.post("/projects/{project_id}/configure/apply", response_model=PTMPConfigStatusResponse)
def apply_configuration(
    project_id: str,
    req: PTMPConfigApplyRequest = PTMPConfigApplyRequest(),
    db: Session = Depends(get_db),
) -> PTMPConfigStatusResponse:
    """Apply network configuration to Cisco Packet Tracer devices over PTMP IPC."""
    try:
        return packet_tracer_bridge.apply_configuration(project_id=project_id, req=req, db=db)
    except PTMPError as e:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        logger.error(f"Error applying configuration for project {project_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to apply network configuration: {str(e)}",
        )


@router.get("/projects/{project_id}/configure/status", response_model=PTMPConfigStatusResponse)
def get_configuration_status(
    project_id: str,
    db: Session = Depends(get_db),
) -> PTMPConfigStatusResponse:
    """Retrieve network configuration execution status and logs for a project."""
    try:
        return packet_tracer_bridge.get_configuration_status(project_id=project_id, db=db)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        logger.error(f"Error querying configuration status for project {project_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to query configuration status: {str(e)}",
        )


@router.post("/projects/{project_id}/configure/cancel", response_model=PTMPConfigCancelResponse)
def cancel_configuration(project_id: str) -> PTMPConfigCancelResponse:
    """Request cancellation of an active network configuration task."""
    try:
        return packet_tracer_bridge.cancel_configuration(project_id=project_id)
    except Exception as e:
        logger.error(f"Error cancelling configuration for project {project_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to cancel network configuration: {str(e)}",
        )




