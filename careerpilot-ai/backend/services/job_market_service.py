from __future__ import annotations

from typing import Dict


DEFAULT_MARKET_BY_ROLE: Dict[str, Dict[str, int]] = {
    "ml engineer": {
        "Python": 95,
        "Machine Learning": 95,
        "PyTorch": 88,
        "Docker": 82,
        "System Design": 80,
        "SQL": 75,
    },
    "backend engineer": {
        "Python": 90,
        "FastAPI": 82,
        "Docker": 84,
        "System Design": 88,
        "AWS": 86,
        "SQL": 78,
    },
    "sde-1": {
        "DSA": 96,
        "System Design": 72,
        "Behavioral": 74,
        "CS Fundamentals": 86,
        "Python": 70,
    },
}


def get_market_demand(target_role: str) -> Dict[str, int]:
    role = (target_role or "").strip().lower()
    return DEFAULT_MARKET_BY_ROLE.get(role, DEFAULT_MARKET_BY_ROLE["ml engineer"])
