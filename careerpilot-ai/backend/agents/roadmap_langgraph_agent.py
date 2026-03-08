from __future__ import annotations

import json
from statistics import mean
from typing import Dict, List, Optional, TypedDict

from ..config import settings
from ..database.schemas import RoadmapTask, SkillScore


class RoadmapGraphState(TypedDict, total=False):
    target_role: str
    weeks: int
    skill_gaps: List[str]
    market_demand: Dict[str, int]
    detected_skills: List[SkillScore]
    progress_records: List[dict]
    priority: List[str]
    progress: Dict[str, float]
    pace_label: str
    hour_boost: int
    fallback_tasks: List[RoadmapTask]
    llm_json: str
    tasks: List[RoadmapTask]
    summary: str


class RoadmapLangGraphAgent:
    """LangChain + LangGraph roadmap generator using Azure OpenAI.

    Falls back to deterministic tasks when LangGraph dependencies or Azure config are unavailable.
    """

    def __init__(self) -> None:
        self.endpoint = (settings.azure_openai_endpoint or "").rstrip("/")
        self.api_key = settings.azure_openai_api_key or ""
        self.deployment = settings.azure_openai_deployment or ""
        self.api_version = settings.azure_openai_api_version or "2024-02-15-preview"

    @property
    def configured(self) -> bool:
        return bool(self.endpoint and self.api_key and self.deployment)

    def run(
        self,
        target_role: str,
        skill_gaps: List[str],
        weeks: int,
        market_demand: Dict[str, int],
        detected_skills: List[SkillScore],
        progress_records: List[dict],
    ) -> Optional[Dict[str, object]]:
        try:
            from langchain_core.messages import HumanMessage, SystemMessage
            from langchain_openai import AzureChatOpenAI
            from langgraph.graph import END, StateGraph
        except Exception:
            return None

        progress = self._progress_profile(progress_records)
        priority = self._priority_skills(skill_gaps, market_demand, detected_skills)
        pace_label, hour_boost = self._pace_mode(progress)
        fallback_tasks = self._fallback_tasks(priority, weeks, hour_boost)

        initial: RoadmapGraphState = {
            "target_role": target_role,
            "weeks": weeks,
            "skill_gaps": skill_gaps,
            "market_demand": market_demand,
            "detected_skills": detected_skills,
            "progress_records": progress_records,
            "priority": priority,
            "progress": progress,
            "pace_label": pace_label,
            "hour_boost": hour_boost,
            "fallback_tasks": fallback_tasks,
        }

        def build_prompt_node(state: RoadmapGraphState) -> RoadmapGraphState:
            payload = {
                "target_role": state["target_role"],
                "weeks": state["weeks"],
                "priority_skills": state["priority"],
                "skill_gaps": state["skill_gaps"],
                "market_demand": state["market_demand"],
                "progress": state["progress"],
                "pace_label": state["pace_label"],
                "fallback_tasks": [t.model_dump() for t in state["fallback_tasks"]],
            }
            return {"llm_json": json.dumps(payload)}

        def llm_node(state: RoadmapGraphState) -> RoadmapGraphState:
            if not self.configured:
                return {
                    "summary": self._summary(state),
                    "tasks": state["fallback_tasks"],
                }

            llm = AzureChatOpenAI(
                azure_endpoint=self.endpoint,
                api_key=self.api_key,
                azure_deployment=self.deployment,
                api_version=self.api_version,
                temperature=0.2,
                max_tokens=1200,
            )

            system = (
                "You are an expert roadmap planner. Return strict JSON only with keys: "
                "roadmap_summary and tasks. tasks must be list of week, title, focus_skill, estimated_hours, status. "
                "status must be planned."
            )

            try:
                response = llm.invoke(
                    [
                        SystemMessage(content=system),
                        HumanMessage(content=state["llm_json"]),
                    ]
                )
                content = getattr(response, "content", "")
                if isinstance(content, list):
                    content = " ".join(str(x) for x in content)

                parsed = json.loads(str(content)) if content else {}
                tasks = self._normalize_ai_tasks(parsed.get("tasks"), state["fallback_tasks"], int(state["weeks"]))
                summary = parsed.get("roadmap_summary")
                if not isinstance(summary, str) or not summary.strip():
                    summary = self._summary(state)
                return {
                    "summary": summary,
                    "tasks": tasks,
                }
            except Exception:
                return {
                    "summary": self._summary(state),
                    "tasks": state["fallback_tasks"],
                }

        graph = StateGraph(RoadmapGraphState)
        graph.add_node("build_prompt", build_prompt_node)
        graph.add_node("generate", llm_node)
        graph.set_entry_point("build_prompt")
        graph.add_edge("build_prompt", "generate")
        graph.add_edge("generate", END)

        app = graph.compile()
        result = app.invoke(initial)
        tasks = result.get("tasks")
        summary = result.get("summary")

        if not isinstance(tasks, list) or not isinstance(summary, str):
            return None

        return {
            "summary": summary,
            "tasks": tasks,
        }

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

    def _pace_mode(self, progress: Dict[str, float]) -> tuple[str, int]:
        completion_rate = float(progress.get("completion_rate", 70.0))
        accuracy = float(progress.get("accuracy", 68.0))

        if completion_rate >= 85.0 and accuracy >= 80.0:
            return "accelerated", 2
        if completion_rate < 65.0 or accuracy < 60.0:
            return "recovery", -1
        return "steady", 0

    def _fallback_tasks(self, priority: List[str], weeks: int, hour_boost: int) -> List[RoadmapTask]:
        weekly_intent = {
            1: "foundation sprint",
            2: "guided practice",
            3: "project application",
            4: "mock interview loop",
        }

        tasks: List[RoadmapTask] = []
        for week in range(1, weeks + 1):
            focus = priority[(week - 1) % len(priority)]
            intent = weekly_intent.get(((week - 1) % 4) + 1, "deep practice")
            estimated_hours = max(5, 8 + (week // 2) + hour_boost)
            tasks.append(
                RoadmapTask(
                    week=week,
                    title=f"Week {week} ({intent}): Build depth in {focus}",
                    focus_skill=focus,
                    estimated_hours=estimated_hours,
                    status="planned",
                )
            )
        return tasks

    def _summary(self, state: RoadmapGraphState) -> str:
        priority = state.get("priority") or []
        progress = state.get("progress") or {}
        pace_label = state.get("pace_label", "steady")
        completion = float(progress.get("completion_rate", 70.0))
        accuracy = float(progress.get("accuracy", 68.0))
        return (
            f"Dynamic {state.get('target_role', 'Career')} roadmap generated in {pace_label} mode, "
            f"prioritizing {', '.join(priority[:3])}. "
            f"Observed completion {completion:.1f}% and accuracy {accuracy:.1f}%."
        )

    def _normalize_ai_tasks(self, ai_tasks: object, fallback_tasks: List[RoadmapTask], weeks: int) -> List[RoadmapTask]:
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
