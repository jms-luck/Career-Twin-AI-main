from __future__ import annotations

from typing import Dict, List, Set

from ..resume_parser import extract_skills_from_text


LANGUAGE_SKILL_MAP = {
    "python": "Python",
    "javascript": "JavaScript",
    "typescript": "TypeScript",
    "go": "Go",
    "java": "Java",
    "c++": "C++",
}


def _skill_from_repo_name(repo_name: str) -> Set[str]:
    lowered = (repo_name or "").lower()
    tags: Set[str] = set()
    if "fastapi" in lowered or "api" in lowered:
        tags.add("FastAPI")
        tags.add("Backend Development")
    if "ml" in lowered or "machine" in lowered:
        tags.add("Machine Learning")
    if "docker" in lowered:
        tags.add("Docker")
    if "system" in lowered or "design" in lowered:
        tags.add("System Design")
    return tags


def infer_skills_from_profile(profile_data: Dict[str, object]) -> List[str]:
    found: Set[str] = set()

    github = profile_data.get("github") if isinstance(profile_data, dict) else {}
    if isinstance(github, dict):
        for lang in github.get("top_languages", []):
            normalized = LANGUAGE_SKILL_MAP.get(str(lang).strip().lower())
            if normalized:
                found.add(normalized)
            else:
                found.add(str(lang))

        # Add signal-based skill hints from profile metadata and insights text.
        for signal in github.get("activity_heatmap", [])[:3]:
            if isinstance(signal, dict) and signal.get("count", 0) > 0:
                found.add("Consistent Coding")
                break

    leetcode = profile_data.get("leetcode") if isinstance(profile_data, dict) else {}
    if isinstance(leetcode, dict):
        if int(leetcode.get("total_solved", 0)) > 200:
            found.add("Algorithms")
        if int(leetcode.get("hard_solved", 0)) > 25:
            found.add("Advanced Problem Solving")
        for topic in leetcode.get("top_topic_tags", [])[:4]:
            if isinstance(topic, str) and topic:
                found.add(topic.title())

    codeforces = profile_data.get("codeforces") if isinstance(profile_data, dict) else {}
    if isinstance(codeforces, dict) and int(codeforces.get("problems_solved", 0)) > 150:
        found.add("Competitive Programming")

    if isinstance(github, dict):
        profile_text = " ".join([
            str(github.get("bio", "")),
            " ".join(str(x) for x in github.get("top_languages", [])),
        ]).strip()
        if profile_text:
            found.update(extract_skills_from_text(profile_text))

    return sorted(found)


def confidence_score(skill: str, market_demand: Dict[str, int]) -> float:
    demand = market_demand.get(skill, 55)
    baseline = 0.58
    return min(0.98, max(0.5, baseline + (demand / 1000.0)))
