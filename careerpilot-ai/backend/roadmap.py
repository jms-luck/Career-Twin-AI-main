from __future__ import annotations

from typing import Dict, List


def _focus_areas(gap_scores: Dict[str, int]) -> List[str]:
    sorted_items = sorted(gap_scores.items(), key=lambda x: x[1], reverse=True)
    return [name for name, _ in sorted_items[:2]]


def build_roadmap(skills: Dict[str, int], weeks: int = 6) -> List[dict]:
    gaps = {k: max(0, 100 - int(v)) for k, v in skills.items()}
    focus = _focus_areas(gaps) if gaps else ["DSA", "System Design"]

    plan: List[dict] = []
    for week in range(1, weeks + 1):
        leetcode_target = 12 + (week * 2)
        goals = [
            f"Improve {focus[0]} through guided practice",
            f"Build confidence in {focus[1]} with review sessions",
            "Track mistakes and revise weak topics",
        ]
        tasks = [
            f"Solve {leetcode_target // 6} Leetcode problems daily",
            "Practice one system design case study",
            "Behavioral prep: STAR story drill",
            "Review notes and error log",
        ]
        plan.append(
            {
                "week": week,
                "goals": goals,
                "daily_tasks": tasks,
                "leetcode_target": leetcode_target,
            }
        )

    return plan
