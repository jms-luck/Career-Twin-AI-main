from __future__ import annotations

from datetime import date
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class PlatformHandles(BaseModel):
    github_username: Optional[str] = None
    leetcode_username: Optional[str] = None
    codeforces_username: Optional[str] = None
    codechef_username: Optional[str] = None
    atcoder_username: Optional[str] = None


class ProfileImportRequest(BaseModel):
    user_id: str = Field(..., min_length=1)
    handles: PlatformHandles


class ProfileImportResponse(BaseModel):
    user_id: str
    profile_data: Dict[str, object]
    source_summary: Dict[str, object]
    events_emitted: List[str]


class SkillScore(BaseModel):
    skill: str
    confidence: float = Field(..., ge=0.0, le=1.0)


class SkillsAnalyzeRequest(BaseModel):
    user_id: str = Field(..., min_length=1)
    target_role: str = Field(default="ML Engineer")


class SkillsAnalyzeResponse(BaseModel):
    user_id: str
    detected_skills: List[SkillScore]
    market_demand: Dict[str, int]
    skill_gaps: List[str]
    events_emitted: List[str]


class SkillsViewResponse(BaseModel):
    user_id: str
    detected_skills: List[SkillScore]
    market_demand: Dict[str, int]
    skill_gaps: List[str]


class RoadmapTask(BaseModel):
    week: int
    title: str
    focus_skill: str
    estimated_hours: int
    status: str = "planned"


class RoadmapGenerateRequest(BaseModel):
    user_id: str
    target_role: str = Field(default="ML Engineer")
    weeks: int = Field(default=6, ge=1, le=24)


class RoadmapGenerateResponse(BaseModel):
    user_id: str
    target_role: str
    roadmap_summary: str
    tasks: List[RoadmapTask]
    events_emitted: List[str]


class RoadmapViewResponse(BaseModel):
    user_id: str
    target_role: str
    roadmap_summary: str
    tasks: List[RoadmapTask]


class ProgressUpdateRequest(BaseModel):
    user_id: str
    date: date
    tasks_completed: int = Field(..., ge=0)
    tasks_planned: int = Field(..., ge=0)
    accuracy: float = Field(..., ge=0.0, le=100.0)
    study_hours: float = Field(..., ge=0.0)
    mock_interview_score: float = Field(default=0.0, ge=0.0, le=100.0)


class ProgressUpdateResponse(BaseModel):
    user_id: str
    saved: bool
    roadmap_regenerated: bool
    events_emitted: List[str]


class InterviewMockRequest(BaseModel):
    user_id: str
    target_role: str = Field(default="ML Engineer")
    prompt: str = Field(..., min_length=3)


class InterviewMockResponse(BaseModel):
    user_id: str
    question: str
    ideal_answer_outline: List[str]
    feedback: str
    recommended_topics: List[str]
