from __future__ import annotations

from typing import Dict

from ..career_insights import fetch_github_insights


def fetch_github_profile(username: str) -> Dict[str, object]:
    if not username:
        return {}
    return fetch_github_insights(username)
