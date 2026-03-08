from __future__ import annotations

from statistics import mean
from typing import Any, Dict, List

from ..database.schemas import RoadmapTask, SkillScore
from .roadmap_langgraph_agent import RoadmapLangGraphAgent
from ..services.azure_openai_service import AzureOpenAIRoadmapService


class RoadmapPlannerAgent:
    def __init__(self) -> None:
        self.langgraph_agent = RoadmapLangGraphAgent()
        self.azure_openai = AzureOpenAIRoadmapService()

    def _progress_profile(self, progress_records: List[dict]) -> Dict[str, float]:
        if not progress_records:
            return {
                "completion_rate": 70.0,
                "accuracy": 68.0,
                "study_hours": 2.5,
            }

        completion_rates: List[float] = []
        for row in progress_records:
            planned = float(row.get("tasks_planned", 0) or 0)
            completed = float(row.get("tasks_completed", 0) or 0)
            completion_rates.append((completed / planned * 100.0) if planned > 0 else 0.0)

        return {
            "completion_rate": float(mean(completion_rates)) if completion_rates else 0.0,
            "accuracy": float(mean(float(r.get("accuracy", 0) or 0) for r in progress_records)),
            "study_hours": float(mean(float(r.get("study_hours", 0) or 0) for r in progress_records)),
        }

    def _priority_skills(
        self,
        skill_gaps: List[str],
        market_demand: Dict[str, int],
        detected_skills: List[SkillScore],
    ) -> List[str]:
        confidence_by_skill = {s.skill.lower(): float(s.confidence) for s in detected_skills}

        ranked: List[tuple[str, float]] = []
        for skill, demand in market_demand.items():
            key = skill.lower()
            confidence = confidence_by_skill.get(key, 0.0)
            is_gap_bonus = 25.0 if any(g.lower() == key for g in skill_gaps) else 0.0
            score = float(demand) + ((1.0 - confidence) * 30.0) + is_gap_bonus
            ranked.append((skill, score))

        ranked.sort(key=lambda x: x[1], reverse=True)
        ordered = [skill for skill, _ in ranked]
        if not ordered:
            return ["System Design", "Docker", "Interview Practice"]
        return ordered

    def run(
        self,
        target_role: str,
        skill_gaps: List[str],
        weeks: int,
        market_demand: Dict[str, int],
        detected_skills: List[SkillScore],
        progress_records: List[dict],
    ) -> Dict[str, object]:
        if not skill_gaps:
            skill_gaps = ["System Design", "Docker", "Interview Practice"]

        # Primary path: LangChain + LangGraph dynamic agent.
        graph_result = self.langgraph_agent.run(
            target_role=target_role,
            skill_gaps=skill_gaps,
            weeks=weeks,
            market_demand=market_demand,
            detected_skills=detected_skills,
            progress_records=progress_records,
        )
        if graph_result:
            return graph_result

        progress = self._progress_profile(progress_records)
        priority = self._priority_skills(skill_gaps, market_demand, detected_skills)

        completion_rate = progress["completion_rate"]
        accuracy = progress["accuracy"]

        if completion_rate >= 85.0 and accuracy >= 80.0:
            pace_label = "accelerated"
            hour_boost = 2
        elif completion_rate < 65.0 or accuracy < 60.0:
            pace_label = "recovery"
            hour_boost = -1
        else:
            pace_label = "steady"
            hour_boost = 0

        weekly_intent = {
            1: "foundation sprint",
            2: "guided practice",
            3: "project application",
            4: "mock interview loop",
        }

        tasks_fallback: List[RoadmapTask] = []
        for week in range(1, weeks + 1):
            focus = priority[(week - 1) % len(priority)]
            intent = weekly_intent.get(((week - 1) % 4) + 1, "deep practice")
            estimated_hours = max(5, 8 + (week // 2) + hour_boost)
            tasks_fallback.append(
                RoadmapTask(
                    week=week,
                    title=f"Week {week} ({intent}): Build depth in {focus}",
                    focus_skill=focus,
                    estimated_hours=estimated_hours,
                    status="planned",
                )
            )

        summary = (
            f"Dynamic {target_role} roadmap generated in {pace_label} mode, "
            f"prioritizing {', '.join(priority[:3])}. "
            f"Observed completion {completion_rate:.1f}% and accuracy {accuracy:.1f}%."
        )

        ai_payload = {
            "target_role": target_role,
            "weeks": weeks,
            "priority_skills": priority,
            "skill_gaps": skill_gaps,
            "market_demand": market_demand,
            "progress": {
                "completion_rate": round(completion_rate, 2),
                "accuracy": round(accuracy, 2),
                "study_hours": round(progress["study_hours"], 2),
            },
            "pace_label": pace_label,
            "fallback_tasks": [task.model_dump() for task in tasks_fallback],
        }

        ai_result = self.azure_openai.generate_roadmap(ai_payload)
        if not ai_result:
            return {"summary": summary, "tasks": tasks_fallback}

        ai_summary = ai_result.get("roadmap_summary")
        ai_tasks = ai_result.get("tasks")
        normalized_tasks = self._normalize_ai_tasks(ai_tasks, tasks_fallback, weeks)

        return {
            "summary": str(ai_summary) if isinstance(ai_summary, str) and ai_summary.strip() else summary,
            "tasks": normalized_tasks,
        }

    def _normalize_ai_tasks(
        self,
        ai_tasks: Any,
        fallback_tasks: List[RoadmapTask],
        weeks: int,
    ) -> List[RoadmapTask]:
        if not isinstance(ai_tasks, list):
            return fallback_tasks

        tasks: List[RoadmapTask] = []
        for idx, item in enumerate(ai_tasks, start=1):
            if not isinstance(item, dict):
                continue

            week = int(item.get("week", idx) or idx)
            title = str(item.get("title", f"Week {week}: Deep practice"))
            focus_skill = str(item.get("focus_skill", "General Interview Prep"))
            estimated_hours_raw = item.get("estimated_hours", 8)
            try:
                estimated_hours = max(5, min(16, int(estimated_hours_raw)))
            except Exception:
                estimated_hours = 8

            status = str(item.get("status", "planned"))
            if status != "planned":
                status = "planned"

            tasks.append(
                RoadmapTask(
                    week=week,
                    title=title,
                    focus_skill=focus_skill,
                    estimated_hours=estimated_hours,
                    status=status,
                )
            )

            if len(tasks) >= weeks:
                break

        if not tasks:
            return fallback_tasks

        while len(tasks) < weeks:
            tasks.append(fallback_tasks[len(tasks)])

        return tasks[:weeks]
