from __future__ import annotations

from fastapi import APIRouter

from ..agents.orchestrator import AgentOrchestrator
from ..database.schemas import InterviewMockRequest, InterviewMockResponse

router = APIRouter(prefix="/interview", tags=["interview"])
orchestrator = AgentOrchestrator()


@router.post("/mock", response_model=InterviewMockResponse)
def interview_mock(req: InterviewMockRequest) -> InterviewMockResponse:
    out = orchestrator.run_interview_mock(req.prompt, req.target_role)
    return InterviewMockResponse(
        user_id=req.user_id,
        question=out["question"],
        ideal_answer_outline=out["ideal_answer_outline"],
        feedback=out["feedback"],
        recommended_topics=out["recommended_topics"],
    )
