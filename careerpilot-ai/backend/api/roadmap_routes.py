from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..agents.orchestrator import AgentOrchestrator
from ..database.repository import get_roadmap, get_skills, save_roadmap
from ..database.schemas import (
    ProgressUpdateRequest,
    ProgressUpdateResponse,
    RoadmapGenerateRequest,
    RoadmapGenerateResponse,
    RoadmapViewResponse,
)
from ..services.event_service import emit_domain_event
from ..storage import add_progress

router = APIRouter(tags=["roadmap", "progress"])
orchestrator = AgentOrchestrator()


@router.post("/roadmap/generate", response_model=RoadmapGenerateResponse)
def generate_roadmap(req: RoadmapGenerateRequest) -> RoadmapGenerateResponse:
    skills = get_skills(req.user_id)
    if not skills:
        raise HTTPException(status_code=404, detail="Analyze skills before generating roadmap")

    result = orchestrator.run_roadmap_generation(
        user_id=req.user_id,
        target_role=req.target_role,
        skill_gaps=skills.skill_gaps,
        weeks=req.weeks,
        market_demand=skills.market_demand,
        detected_skills=skills.detected_skills,
    )
    response = RoadmapGenerateResponse(
        user_id=req.user_id,
        target_role=req.target_role,
        roadmap_summary=result["summary"],
        tasks=result["tasks"],
        events_emitted=result["events"],
    )
    save_roadmap(req.user_id, response)
    for event_name in response.events_emitted:
        emit_domain_event(event_name, {"user_id": req.user_id, "target_role": req.target_role})
    return response


@router.get("/roadmap/{user_id}", response_model=RoadmapViewResponse)
def get_user_roadmap(user_id: str) -> RoadmapViewResponse:
    road = get_roadmap(user_id)
    if not road:
        raise HTTPException(status_code=404, detail="No roadmap found for this user")

    return RoadmapViewResponse(
        user_id=road.user_id,
        target_role=road.target_role,
        roadmap_summary=road.roadmap_summary,
        tasks=road.tasks,
    )


@router.post("/progress/update", response_model=ProgressUpdateResponse)
def update_progress(req: ProgressUpdateRequest) -> ProgressUpdateResponse:
    try:
        add_progress(req.model_dump())
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    should_regenerate = orchestrator.run_progress_adaptation(req.tasks_completed, req.tasks_planned, req.accuracy)
    events = ["skill.score.changed"]
    if should_regenerate:
        events.append("roadmap.completed")

    for event_name in events:
        emit_domain_event(event_name, {"user_id": req.user_id, "date": req.date.isoformat()})

    return ProgressUpdateResponse(
        user_id=req.user_id,
        saved=True,
        roadmap_regenerated=should_regenerate,
        events_emitted=events,
    )
