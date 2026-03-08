from __future__ import annotations

from typing import Dict, Optional

from .schemas import RoadmapGenerateResponse, SkillsAnalyzeResponse


_profile_store: Dict[str, Dict[str, object]] = {}
_skills_store: Dict[str, SkillsAnalyzeResponse] = {}
_roadmap_store: Dict[str, RoadmapGenerateResponse] = {}


def save_profile(user_id: str, profile_data: Dict[str, object]) -> None:
    _profile_store[user_id] = profile_data


def get_profile(user_id: str) -> Optional[Dict[str, object]]:
    return _profile_store.get(user_id)


def save_skills(user_id: str, data: SkillsAnalyzeResponse) -> None:
    _skills_store[user_id] = data


def get_skills(user_id: str) -> Optional[SkillsAnalyzeResponse]:
    return _skills_store.get(user_id)


def save_roadmap(user_id: str, data: RoadmapGenerateResponse) -> None:
    _roadmap_store[user_id] = data


def get_roadmap(user_id: str) -> Optional[RoadmapGenerateResponse]:
    return _roadmap_store.get(user_id)
