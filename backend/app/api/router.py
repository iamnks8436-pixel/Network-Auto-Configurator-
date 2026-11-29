"""Main API router combining all endpoint routers."""
from fastapi import APIRouter
from app.api.endpoints import health, projects, uploads, topology, imports, intelligence, packet_tracer, autonomous, routing, pnetlab, pnetlab_automation

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(projects.router)
api_router.include_router(uploads.router)
api_router.include_router(topology.router)
api_router.include_router(imports.router)
api_router.include_router(intelligence.router)
api_router.include_router(packet_tracer.router)
api_router.include_router(autonomous.router)
api_router.include_router(routing.router)
api_router.include_router(pnetlab.router)
api_router.include_router(pnetlab_automation.router)



