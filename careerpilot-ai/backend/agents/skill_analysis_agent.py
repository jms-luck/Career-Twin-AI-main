from __future__ import annotations

from typing import Dict, List

from ..database.schemas import SkillScore
from ..services.skill_service import confidence_score, infer_skills_from_profile


class SkillAnalysisAgent:
    def run(self, profile_data: Dict[str, object], market_demand: Dict[str, int]) -> List[SkillScore]:
        skills = infer_skills_from_profile(profile_data)
        return [
            SkillScore(skill=skill, confidence=confidence_score(skill, market_demand))
            for skill in skills
        ]
