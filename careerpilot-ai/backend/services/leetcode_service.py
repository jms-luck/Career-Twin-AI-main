from __future__ import annotations

from typing import Dict

from ..career_insights import (
    fetch_atcoder_insights,
    fetch_codechef_insights,
    fetch_codeforces_insights,
    fetch_leetcode_insights,
)


def fetch_leetcode_profile(username: str) -> Dict[str, object]:
    if not username:
        return {}
    return fetch_leetcode_insights(username)


def fetch_codeforces_profile(username: str) -> Dict[str, object]:
    if not username:
        return {}
    return fetch_codeforces_insights(username)


def fetch_codechef_profile(username: str) -> Dict[str, object]:
    if not username:
        return {}
    return fetch_codechef_insights(username)


def fetch_atcoder_profile(username: str) -> Dict[str, object]:
    if not username:
        return {}
    return fetch_atcoder_insights(username)
