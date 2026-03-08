from __future__ import annotations

from datetime import datetime
from typing import Dict, List

from ..database.repository import get_profile
from ..database.schemas import RoadmapTask, SkillScore
from ..storage import get_user_progress
from .gap_agent import GapAnalysisAgent
from .interview_agent import InterviewCoachAgent
from .market_intelligence_agent import MarketIntelligenceAgent
from .profile_agent import ProfileAgent
from .progress_monitoring_agent import ProgressMonitoringAgent
from .recommendation_agent import RecommendationAgent
from .roadmap_agent import RoadmapPlannerAgent
from .skill_analysis_agent import SkillAnalysisAgent


class AgentOrchestrator:
    def __init__(self) -> None:
        self.profile_agent = ProfileAgent()
        self.market_agent = MarketIntelligenceAgent()
        self.skill_agent = SkillAnalysisAgent()
        self.gap_agent = GapAnalysisAgent()
        self.roadmap_agent = RoadmapPlannerAgent()
        self.progress_agent = ProgressMonitoringAgent()
        self.recommendation_agent = RecommendationAgent()
        self.interview_agent = InterviewCoachAgent()

    def run_profile_import(self, handles: Dict[str, str | None]) -> Dict[str, object]:
        profile_data = self.profile_agent.run(handles)
        summary = {
            "sources_connected": [k for k in ["github", "leetcode", "codeforces", "codechef", "atcoder"] if profile_data.get(k)],
            "errors": profile_data.get("errors", []),
            "imported_at": datetime.utcnow().isoformat(),
        }
        return {"profile_data": profile_data, "summary": summary, "events": ["profile.updated"]}

    def run_skill_analysis(self, user_id: str, target_role: str) -> Dict[str, object]:
        profile_data = get_profile(user_id)
        if not profile_data:
            raise ValueError("Profile not found. Run /profiles/import first.")

        market = self.market_agent.run(target_role)
        market_demand = market["market_demand"]
        detected: List[SkillScore] = self.skill_agent.run(profile_data, market_demand)
        gaps = self.gap_agent.run(detected, market_demand)
        return {
            "detected": detected,
            "market_demand": market_demand,
            "gaps": gaps,
            "events": ["skill.score.changed"],
        }

    def run_roadmap_generation(
        self,
        user_id: str,
        target_role: str,
        skill_gaps: List[str],
        weeks: int,
        market_demand: Dict[str, int],
        detected_skills: List[SkillScore],
    ) -> Dict[str, object]:
        try:
            progress_records = get_user_progress(user_id)
        except RuntimeError:
            progress_records = []

        result = self.roadmap_agent.run(
            target_role=target_role,
            skill_gaps=skill_gaps,
            weeks=weeks,
            market_demand=market_demand,
            detected_skills=detected_skills,
            progress_records=progress_records,
        )
        tasks: List[RoadmapTask] = result["tasks"]
        return {
            "summary": result["summary"],
            "tasks": tasks,
            "events": ["roadmap.completed"],
        }

    def run_progress_adaptation(self, tasks_completed: int, tasks_planned: int, accuracy: float) -> bool:
        return self.progress_agent.should_regenerate_roadmap(tasks_completed, tasks_planned, accuracy)

    def run_interview_mock(self, prompt: str, target_role: str) -> Dict[str, object]:
        topics = self.recommendation_agent.recommend_topics(target_role)
        out = self.interview_agent.run(prompt, topics)
        return {
            **out,
            "recommended_topics": topics,
        }
