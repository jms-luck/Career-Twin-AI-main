from __future__ import annotations

from typing import Dict


company_requirements = {
    "amazon sde-1": {
        "DSA": 40,
        "System Design": 25,
        "Behavioral": 15,
        "CS Fundamentals": 20,
    },
    "google swe": {
        "DSA": 45,
        "System Design": 25,
        "Behavioral": 10,
        "CS Fundamentals": 20,
    },
}


def normalize_role(company: str, role: str) -> str:
    return f"{company} {role}".strip().lower()


def get_required_weights(company: str, role: str) -> Dict[str, int]:
    key = normalize_role(company, role)
    return company_requirements.get(key, company_requirements["amazon sde-1"])


def calculate_gap_scores(user_scores: Dict[str, int], required_weights: Dict[str, int]) -> Dict[str, int]:
    # Higher gap means more focus needed in the prep plan.
    gaps: Dict[str, int] = {}
    for skill in required_weights:
        score = int(user_scores.get(skill, 0))
        gaps[skill] = max(0, 100 - score)
    return gaps


def calculate_readiness(user_scores: Dict[str, int], required_weights: Dict[str, int]) -> int:
    total_weight = sum(required_weights.values())
    if total_weight == 0:
        return 0

    weighted_sum = 0.0
    for skill, weight in required_weights.items():
        weighted_sum += float(user_scores.get(skill, 0)) * (weight / total_weight)

    return int(round(max(0.0, min(100.0, weighted_sum))))
