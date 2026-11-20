"""FastAPI endpoints for Cisco Packet Tracer 9.0.0 integration bridge."""
from fastapi import APIRouter, HTTPException, status
from app.core.logging import logger
from app.integrations.packet_tracer import packet_tracer_bridge
from app.schemas.packet_tracer import (
    PacketTracerStatusResponse,
    PacketTracerLaunchRequest,
    PacketTracerLaunchResponse,
    PacketTracerTerminateRequest,
    PacketTracerTerminateResponse,
    PacketTracerCatalogResponse,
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
