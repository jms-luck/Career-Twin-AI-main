from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..agents.orchestrator import AgentOrchestrator
from ..database.repository import get_skills, save_skills
from ..database.schemas import SkillsAnalyzeRequest, SkillsAnalyzeResponse, SkillsViewResponse
from ..services.event_service import emit_domain_event

router = APIRouter(prefix="/skills", tags=["skills"])
orchestrator = AgentOrchestrator()


@router.post("/analyze", response_model=SkillsAnalyzeResponse)
def analyze_skills(req: SkillsAnalyzeRequest) -> SkillsAnalyzeResponse:
    try:
        result = orchestrator.run_skill_analysis(req.user_id, req.target_role)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    response = SkillsAnalyzeResponse(
        user_id=req.user_id,
        detected_skills=result["detected"],
        market_demand=result["market_demand"],
        skill_gaps=result["gaps"],
        events_emitted=result["events"],
    )
    save_skills(req.user_id, response)
    for event_name in response.events_emitted:
        emit_domain_event(event_name, {"user_id": req.user_id, "target_role": req.target_role})
    return response


@router.get("/{user_id}", response_model=SkillsViewResponse)
def view_skills(user_id: str) -> SkillsViewResponse:
    data = get_skills(user_id)
    if not data:
        raise HTTPException(status_code=404, detail="No skill analysis found for this user")

    return SkillsViewResponse(
        user_id=user_id,
        detected_skills=data.detected_skills,
        market_demand=data.market_demand,
        skill_gaps=data.skill_gaps,
    )
