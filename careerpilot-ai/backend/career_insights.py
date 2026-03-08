from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional
from urllib.parse import urlencode

import httpx

from .config import settings

GITHUB_API = "https://api.github.com"
GITHUB_GRAPHQL_API = "https://api.github.com/graphql"
LEETCODE_GRAPHQL = "https://leetcode.com/graphql"
CODEFORCES_API = "https://codeforces.com/api"


def _to_int(value: str) -> int:
    digits = re.sub(r"[^0-9]", "", value or "")
    return int(digits) if digits else 0


def _extract_int_with_patterns(text: str, patterns: List[str]) -> int:
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE | re.DOTALL)
        if match:
            return _to_int(match.group(1))
    return 0


def _parse_iso_utc(value: str) -> datetime:
    # GitHub returns timestamps like 2024-01-01T12:00:00Z.
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _fetch_github_contribution_calendar(username: str, days: int, timeout: float = 20.0) -> List[Dict[str, int]]:
    """Fetch GitHub's contribution graph data (date/count) for the last N days.

    This uses GitHub's public contributions endpoint, which mirrors the calendar
    shown on a user's profile.
    """
    today = datetime.now(timezone.utc).date()
    start_day = today - timedelta(days=days - 1)
    query = urlencode({"from": start_day.isoformat(), "to": today.isoformat()})
    url = f"https://github.com/users/{username}/contributions?{query}"

    with httpx.Client(timeout=timeout, headers={"Accept": "text/html"}) as client:
        res = client.get(url)
        if res.status_code >= 400:
            raise RuntimeError(f"GitHub contribution calendar lookup failed: {res.status_code}")
        html = res.text

    # SVG rectangles look like: data-date="2026-03-07" data-count="3"
    matches = re.findall(r'data-date="([0-9]{4}-[0-9]{2}-[0-9]{2})"[^>]*data-count="([0-9]+)"', html)
    if not matches:
        raise RuntimeError("GitHub contribution calendar parse failed")

    contribution_map: Dict[str, int] = {d: int(c) for d, c in matches}

    heatmap: List[Dict[str, int]] = []
    for offset in range(days - 1, -1, -1):
        d = today - timedelta(days=offset)
        key = d.isoformat()
        heatmap.append({"date": key, "count": int(contribution_map.get(key, 0))})
    return heatmap


def _fetch_github_contribution_calendar_graphql_year(
        username: str, token: str, year: int, timeout: float = 20.0
) -> Dict[str, object]:
        """Fetch one full calendar year of GitHub contributions via GraphQL API."""
        from_iso = f"{year}-01-01T00:00:00Z"
        to_iso = f"{year}-12-31T23:59:59Z"

        query = """
        query($login: String!, $from: DateTime!, $to: DateTime!) {
            user(login: $login) {
                contributionsCollection(from: $from, to: $to) {
                    contributionCalendar {
                        totalContributions
                        weeks {
                            contributionDays {
                                date
                                contributionCount
                            }
                        }
                    }
                }
            }
        }
        """

        headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
        }

        with httpx.Client(timeout=timeout, headers=headers) as client:
                res = client.post(
                        GITHUB_GRAPHQL_API,
                    json={"query": query, "variables": {"login": username, "from": from_iso, "to": to_iso}},
                )
                if res.status_code >= 400:
                        raise RuntimeError(f"GitHub GraphQL calendar lookup failed: {res.status_code}")
                payload = res.json()

        if payload.get("errors"):
                raise RuntimeError("GitHub GraphQL calendar lookup failed")

        calendar = (((payload.get("data") or {}).get("user") or {}).get("contributionsCollection") or {}).get(
                "contributionCalendar"
        )
        if not calendar:
                raise RuntimeError("GitHub GraphQL calendar missing")

        weeks = calendar.get("weeks") or []
        contribution_map: Dict[str, int] = {}
        for week in weeks:
                for day in (week.get("contributionDays") or []):
                        day_key = day.get("date")
                        if not day_key:
                                continue
                        contribution_map[day_key] = int(day.get("contributionCount") or 0)

        start_day = datetime(year, 1, 1, tzinfo=timezone.utc).date()
        end_day = datetime(year, 12, 31, tzinfo=timezone.utc).date()
        heatmap: List[Dict[str, int]] = []
        d = start_day
        while d <= end_day:
            key = d.isoformat()
            heatmap.append({"date": key, "count": int(contribution_map.get(key, 0))})
            d += timedelta(days=1)

        return {
                "heatmap": heatmap,
                "total": int(calendar.get("totalContributions") or 0),
        }


def fetch_github_insights(username: str) -> Dict:
    headers = {"Accept": "application/vnd.github+json"}
    if settings.github_api_token:
        headers["Authorization"] = f"Bearer {settings.github_api_token}"

    with httpx.Client(timeout=20.0, headers=headers) as client:
        user_res = client.get(f"{GITHUB_API}/users/{username}")
        if user_res.status_code >= 400:
            raise RuntimeError(f"GitHub user lookup failed: {user_res.status_code} {user_res.text}")
        user = user_res.json()

        repos_res = client.get(
            f"{GITHUB_API}/users/{username}/repos",
            params={"per_page": 100, "sort": "updated"},
        )
        if repos_res.status_code >= 400:
            raise RuntimeError(f"GitHub repos lookup failed: {repos_res.status_code} {repos_res.text}")
        repos = repos_res.json()

        events_res = client.get(
            f"{GITHUB_API}/users/{username}/events/public",
            params={"per_page": 100},
        )
        events = events_res.json() if events_res.status_code < 400 else []

    total_stars = sum(int(r.get("stargazers_count", 0)) for r in repos)
    total_forks = sum(int(r.get("forks_count", 0)) for r in repos)

    lang_count: Dict[str, int] = {}
    for repo in repos:
        lang = repo.get("language")
        if lang:
            lang_count[lang] = lang_count.get(lang, 0) + 1
    top_languages = [k for k, _ in sorted(lang_count.items(), key=lambda kv: kv[1], reverse=True)[:5]]

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=30)
    recent_repo_updates = 0
    for repo in repos:
        updated_at = repo.get("updated_at")
        if not updated_at:
            continue
        if _parse_iso_utc(updated_at) >= cutoff:
            recent_repo_updates += 1

    push_events = sum(1 for e in events if e.get("type") == "PushEvent")

    days = 365
    contribution_total_last_year: Optional[int] = None
    try:
        if settings.github_api_token:
            current_year = datetime.now(timezone.utc).year
            years = [current_year, current_year - 1, current_year - 2, current_year - 3]
            all_points: List[Dict[str, int]] = []
            yearly_totals: Dict[int, int] = {}

            for year in years:
                graph_data = _fetch_github_contribution_calendar_graphql_year(
                    username,
                    settings.github_api_token,
                    year,
                )
                all_points.extend(graph_data["heatmap"])
                yearly_totals[year] = int(graph_data["total"])

            heatmap = sorted(all_points, key=lambda x: x["date"])
            contribution_total_last_year = int(yearly_totals.get(current_year - 1, 0))
        else:
            heatmap = _fetch_github_contribution_calendar(username, days)
    except Exception:
        try:
            heatmap = _fetch_github_contribution_calendar(username, days)
        except Exception:
            # Last fallback: derive a rough activity map from recent push events.
            today = datetime.now(timezone.utc).date()
            event_map: Dict[str, int] = {}
            for event in events:
                if event.get("type") != "PushEvent":
                    continue
                created = event.get("created_at")
                if not created:
                    continue
                day_key = _parse_iso_utc(created).date().isoformat()
                event_map[day_key] = event_map.get(day_key, 0) + 1

            heatmap = []
            for offset in range(days - 1, -1, -1):
                d = today - timedelta(days=offset)
                key = d.isoformat()
                heatmap.append({"date": key, "count": int(event_map.get(key, 0))})

    if contribution_total_last_year is None:
        contribution_total_last_year = sum(int(x.get("count", 0)) for x in heatmap)

    return {
        "username": username,
        "display_name": str(user.get("name") or username),
        "profile_url": str(user.get("html_url") or f"https://github.com/{username}"),
        "avatar_url": str(user.get("avatar_url") or ""),
        "bio": str(user.get("bio") or ""),
        "public_repos": int(user.get("public_repos", 0)),
        "followers": int(user.get("followers", 0)),
        "following": int(user.get("following", 0)),
        "total_stars": total_stars,
        "total_forks": total_forks,
        "top_languages": top_languages,
        "repo_updates_last_30_days": recent_repo_updates,
        "push_events_last_100": push_events,
        "contribution_total_last_year": int(contribution_total_last_year),
        "activity_heatmap": heatmap,
    }


def fetch_leetcode_insights(username: str) -> Dict:
    query = """
    query userPublicProfile($username: String!) {
      matchedUser(username: $username) {
        username
        profile {
          ranking
        }
        submitStatsGlobal {
          acSubmissionNum {
            difficulty
            count
          }
        }
        tagProblemCounts {
          advanced {
            tagName
            problemsSolved
          }
          intermediate {
            tagName
            problemsSolved
          }
          fundamental {
            tagName
            problemsSolved
          }
        }
        languageProblemCount {
          languageName
          problemsSolved
        }
      }
    }
    """

    with httpx.Client(timeout=20.0) as client:
        response = client.post(
            LEETCODE_GRAPHQL,
            json={"query": query, "variables": {"username": username}},
            headers={"Content-Type": "application/json"},
        )

    if response.status_code >= 400:
        raise RuntimeError(f"LeetCode lookup failed: {response.status_code} {response.text}")

    payload = response.json()
    matched = ((payload.get("data") or {}).get("matchedUser"))
    if not matched:
        raise RuntimeError("LeetCode user not found or profile is private")

    ac = (matched.get("submitStatsGlobal") or {}).get("acSubmissionNum") or []
    counts = {entry.get("difficulty", ""): int(entry.get("count", 0)) for entry in ac}

    tag_data = matched.get("tagProblemCounts") or {}
    tag_groups = (tag_data.get("advanced") or []) + (tag_data.get("intermediate") or []) + (tag_data.get("fundamental") or [])
    sorted_tags = sorted(tag_groups, key=lambda x: int(x.get("problemsSolved", 0)), reverse=True)
    top_topic_tags = [x.get("tagName") for x in sorted_tags[:5] if x.get("tagName")]

    lang_data = matched.get("languageProblemCount") or []
    sorted_langs = sorted(lang_data, key=lambda x: int(x.get("problemsSolved", 0)), reverse=True)
    top_languages = [x.get("languageName") for x in sorted_langs[:5] if x.get("languageName")]

    return {
        "username": username,
        "total_solved": int(counts.get("All", 0)),
        "easy_solved": int(counts.get("Easy", 0)),
        "medium_solved": int(counts.get("Medium", 0)),
        "hard_solved": int(counts.get("Hard", 0)),
        "ranking": int((matched.get("profile") or {}).get("ranking") or 0),
        "top_topic_tags": top_topic_tags,
        "top_languages": top_languages,
    }


def fetch_atcoder_insights(username: str) -> Dict:
    profile_url = f"https://atcoder.jp/users/{username}"
    with httpx.Client(timeout=20.0, follow_redirects=True) as client:
        response = client.get(profile_url)
        ac_rank_res = client.get(
            "https://kenkoooo.com/atcoder/atcoder-api/v3/user/ac_rank",
            params={"user": username},
        )

    if response.status_code >= 400:
        raise RuntimeError(f"AtCoder lookup failed: {response.status_code} {response.text}")

    html = response.text
    rating = _extract_int_with_patterns(
        html,
        [
            r"<th[^>]*>\s*Rating\s*</th>\s*<td[^>]*>.*?([0-9,]{1,6}).*?</td>",
            r"<span[^>]*class=\"?rating\"?[^>]*>\s*([^<]+)",
        ],
    )
    solved = 0
    if ac_rank_res.status_code < 400:
        try:
            solved = int((ac_rank_res.json() or {}).get("count") or 0)
        except Exception:
            solved = 0

    if solved == 0:
        solved = _extract_int_with_patterns(
            html,
            [
                r"<th[^>]*>\s*Accepted\s*</th>\s*<td[^>]*>.*?([0-9,]+).*?</td>",
                r"Accepted\s*</span>\s*<span[^>]*>\s*([^<]+)",
            ],
        )

    return {
        "username": username,
        "profile_url": profile_url,
        "rating": int(rating),
        "problems_solved": int(solved),
    }


def fetch_codeforces_insights(username: str) -> Dict:
    profile_url = f"https://codeforces.com/profile/{username}"
    with httpx.Client(timeout=20.0) as client:
        info_res = client.get(f"{CODEFORCES_API}/user.info", params={"handles": username})
        if info_res.status_code >= 400:
            raise RuntimeError(f"Codeforces user lookup failed: {info_res.status_code} {info_res.text}")
        info_payload = info_res.json()
        if info_payload.get("status") != "OK" or not info_payload.get("result"):
            raise RuntimeError("Codeforces user not found")
        user = info_payload["result"][0]

        status_res = client.get(
            f"{CODEFORCES_API}/user.status",
            params={"handle": username, "from": 1, "count": 10000},
        )
        if status_res.status_code >= 400:
            raise RuntimeError(f"Codeforces submissions lookup failed: {status_res.status_code} {status_res.text}")
        status_payload = status_res.json()
        if status_payload.get("status") != "OK":
            raise RuntimeError("Codeforces submissions fetch failed")

    solved_set = set()
    for sub in status_payload.get("result", []):
        if sub.get("verdict") != "OK":
            continue
        problem = sub.get("problem") or {}
        contest_id = problem.get("contestId")
        index = problem.get("index")
        name = problem.get("name")
        if contest_id and index:
            solved_set.add(f"{contest_id}-{index}")
        elif name:
            solved_set.add(str(name))

    return {
        "username": username,
        "profile_url": profile_url,
        "rating": int(user.get("rating") or 0),
        "max_rating": int(user.get("maxRating") or 0),
        "rank": str(user.get("rank") or "unrated"),
        "max_rank": str(user.get("maxRank") or "unrated"),
        "problems_solved": len(solved_set),
    }


def fetch_codechef_insights(username: str) -> Dict:
    profile_url = f"https://www.codechef.com/users/{username}"
    with httpx.Client(timeout=20.0, follow_redirects=True) as client:
        response = client.get(profile_url)

    if response.status_code >= 400:
        raise RuntimeError(f"CodeChef lookup failed: {response.status_code} {response.text}")

    html = response.text
    rating = _extract_int_with_patterns(
        html,
        [
            r"class=\"rating-number\"[^>]*>\s*([0-9,]+)",
            r"\"rating\"\s*:\s*\"?([0-9,]+)\"?",
        ],
    )
    solved = _extract_int_with_patterns(
        html,
        [
            r"Total\s*Problems\s*Solved[^0-9]*([0-9,]+)",
            r"Problems\s*Solved[^0-9]*([0-9,]+)",
            r"Fully\s*Solved\s*\(?\s*([0-9,]+)",
            r"\"fully_solved\"\s*:\s*\{[^}]*\"count\"\s*:\s*([0-9,]+)",
            r"\"problemsSolved\"\s*:\s*([0-9,]+)",
        ],
    )

    return {
        "username": username,
        "profile_url": profile_url,
        "rating": int(rating),
        "problems_solved": int(solved),
    }


def build_placement_insights(github: Optional[Dict], leetcode: Optional[Dict]) -> List[str]:
    insights: List[str] = []

    if leetcode:
        total = leetcode.get("total_solved", 0)
        hard = leetcode.get("hard_solved", 0)
        if total >= 500:
            insights.append("Strong DSA depth: 500+ problems solved is highly competitive for top placements.")
        elif total >= 250:
            insights.append("Good DSA baseline: 250+ solved; target 400+ for high-bar product companies.")
        else:
            insights.append(
                "You are weak in this area (DSA depth); you have to do more consistent practice (easy -> medium -> hard)."
            )

        if hard >= 40:
            insights.append("Hard-problem exposure is strong; this helps for screening rounds at top companies.")
        else:
            insights.append("You are weak in hard problems; you have to do more to improve advanced-round readiness.")

        if leetcode.get("top_topic_tags"):
            insights.append(f"Top LeetCode topics: {', '.join(leetcode['top_topic_tags'][:3])}.")

    if github:
        repos = github.get("public_repos", 0)
        updates = github.get("repo_updates_last_30_days", 0)
        stars = github.get("total_stars", 0)

        if repos >= 10:
            insights.append("Project portfolio is visible (10+ public repos), useful for resume shortlisting.")
        else:
            insights.append("You are weak in project visibility; you have to do more public projects for placements.")

        if updates >= 3:
            insights.append("Recent GitHub activity shows consistency, which is a positive hiring signal.")
        else:
            insights.append("You are weak in recent activity; you have to do more consistent GitHub updates.")

        if stars > 0:
            insights.append("Your repositories have community traction (stars), which helps credibility.")

        if github.get("top_languages"):
            insights.append(f"Top GitHub languages: {', '.join(github['top_languages'][:3])}.")

    if not insights:
        insights.append("Provide at least one username (GitHub or LeetCode) to generate placement insights.")

    return insights
