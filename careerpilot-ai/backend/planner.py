from __future__ import annotations

from typing import Dict


def generate_daily_plan(day_number: int, gap_scores: Dict[str, int]) -> dict:
    sorted_gaps = sorted(gap_scores.items(), key=lambda x: x[1], reverse=True)
    top = sorted_gaps[0][0] if sorted_gaps else "DSA"
    second = sorted_gaps[1][0] if len(sorted_gaps) > 1 else "System Design"

    return {
        "day_number": day_number,
        "morning": f"Solve Leetcode focused on {top}",
        "afternoon": f"Study core concepts in {second}",
        "evening": "Behavioral question practice (STAR)",
        "night": "Review mistakes and plan next day",
    }


def generate_replan(old_problems_per_day: int, completed_problems: int, planned_problems: int) -> dict:
    if planned_problems <= 0:
        planned_problems = 1

    completion_ratio = completed_problems / planned_problems
    if completion_ratio >= 1:
        new_rate = old_problems_per_day
        note = "Maintain pace and add one mock interview this weekend"
    elif completion_ratio >= 0.7:
        new_rate = old_problems_per_day + 1
        note = "Slight increase to recover and keep consistency"
    else:
        new_rate = old_problems_per_day + 2
        note = "Recovery mode: prioritize weak topics and add weekend mock"

    return {
        "old_plan": f"{old_problems_per_day} problems/day",
        "updated_plan": f"{new_rate} problems/day. {note}",
    }


def predict_success(practice_accuracy: float, mock_interview_score: float, task_completion_rate: float) -> float:
    score = (
        0.4 * practice_accuracy
        + 0.35 * mock_interview_score
        + 0.25 * task_completion_rate
    )
    return max(0.0, min(100.0, round(score, 2)))
