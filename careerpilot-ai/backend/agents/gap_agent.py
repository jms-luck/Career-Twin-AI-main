from __future__ import annotations

from typing import Dict, List

from ..database.schemas import SkillScore


class GapAnalysisAgent:
    def run(self, detected_skills: List[SkillScore], market_demand: Dict[str, int]) -> List[str]:
        known = {item.skill.lower() for item in detected_skills}
        gaps: List[str] = []
        for skill, weight in sorted(market_demand.items(), key=lambda x: x[1], reverse=True):
            if skill.lower() not in known and weight >= 70:
                gaps.append(skill)
        return gaps
