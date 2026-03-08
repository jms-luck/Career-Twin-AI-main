from __future__ import annotations

from fastapi import APIRouter

from ..agents.orchestrator import AgentOrchestrator
from ..database.repository import save_profile
from ..database.schemas import ProfileImportRequest, ProfileImportResponse
from ..services.event_service import emit_domain_event

router = APIRouter(prefix="/profiles", tags=["profiles"])
orchestrator = AgentOrchestrator()


@router.post("/import", response_model=ProfileImportResponse)
def import_profiles(req: ProfileImportRequest) -> ProfileImportResponse:
    result = orchestrator.run_profile_import(req.handles.model_dump())
    save_profile(req.user_id, result["profile_data"])
    for event_name in result["events"]:
        emit_domain_event(event_name, {"user_id": req.user_id})
    return ProfileImportResponse(
        user_id=req.user_id,
        profile_data=result["profile_data"],
        source_summary=result["summary"],
        events_emitted=result["events"],
    )
