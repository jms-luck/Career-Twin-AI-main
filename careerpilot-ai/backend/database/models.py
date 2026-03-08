from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Dict, List


@dataclass
class UserModel:
    id: str
    email: str = ""
    full_name: str = ""
    created_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class ProfileModel:
    user_id: str
    github_username: str = ""
    leetcode_username: str = ""
    codeforces_username: str = ""
    codechef_username: str = ""
    atcoder_username: str = ""
    imported_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class SkillScoreModel:
    skill: str
    confidence: float


@dataclass
class SkillModel:
    user_id: str
    scores: List[SkillScoreModel]
    created_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class TaskModel:
    id: str
    title: str
    week: int
    completed: bool = False


@dataclass
class RoadmapModel:
    user_id: str
    summary: str
    tasks: List[TaskModel]
    generated_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class ProgressModel:
    user_id: str
    date: date
    tasks_completed: int
    tasks_planned: int
    accuracy: float
    study_hours: float
    mock_interview_score: float


@dataclass
class JobMarketDataModel:
    role: str
    skill_demand: Dict[str, int]
    updated_at: datetime = field(default_factory=datetime.utcnow)
