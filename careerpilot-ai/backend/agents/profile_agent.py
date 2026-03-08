from __future__ import annotations

from typing import Dict, List

from ..services.github_service import fetch_github_profile
from ..services.leetcode_service import (
    fetch_atcoder_profile,
    fetch_codechef_profile,
    fetch_codeforces_profile,
    fetch_leetcode_profile,
)


class ProfileAgent:
    def run(self, handles: Dict[str, str | None]) -> Dict[str, object]:
        errors: List[str] = []

        def safe_fetch(name: str, fn, value: str | None) -> Dict[str, object]:
            if not value:
                return {}
            try:
                return fn(value)
            except Exception as exc:
                errors.append(f"{name}: {exc}")
                return {}

        github = safe_fetch("GitHub", fetch_github_profile, handles.get("github_username"))
        leetcode = safe_fetch("LeetCode", fetch_leetcode_profile, handles.get("leetcode_username"))
        codeforces = safe_fetch("Codeforces", fetch_codeforces_profile, handles.get("codeforces_username"))
        codechef = safe_fetch("CodeChef", fetch_codechef_profile, handles.get("codechef_username"))
        atcoder = safe_fetch("AtCoder", fetch_atcoder_profile, handles.get("atcoder_username"))

        return {
            "github": github,
            "leetcode": leetcode,
            "codeforces": codeforces,
            "codechef": codechef,
            "atcoder": atcoder,
            "errors": errors,
        }
