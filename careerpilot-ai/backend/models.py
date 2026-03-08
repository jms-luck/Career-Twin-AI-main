from datetime import date
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class ResumeRequest(BaseModel):
    resume_text: str = Field(..., min_length=20)


class SkillExtractionResponse(BaseModel):
    skills_detected: List[str]


class ResumeUploadAnalysisResponse(BaseModel):
    extracted_text: str
    skills_detected: List[str]
    domains_detected: List[str]


class SkillGapRequest(BaseModel):
    company: str
    role: str
    user_scores: Dict[str, int]


class SkillGapResponse(BaseModel):
    normalized_role: str
    user_scores: Dict[str, int]
    required_weights: Dict[str, int]
    gap_scores: Dict[str, int]
    readiness_score: int


class RoadmapRequest(BaseModel):
    user_id: str = "demo-user"
    company: str
    role: str
    skills: Dict[str, int]
    weeks: int = 6


class RoadmapWeek(BaseModel):
    week: int
    goals: List[str]
    daily_tasks: List[str]
    leetcode_target: int


class RoadmapResponse(BaseModel):
    roadmap: List[RoadmapWeek]
    roadmap_saved: bool = False
    todos_created: int = 0


class DailyPlanRequest(BaseModel):
    day_number: int
    gap_scores: Dict[str, int]


class DailyPlanResponse(BaseModel):
    day_number: int
    morning: str
    afternoon: str
    evening: str
    night: str


class ProgressLogRequest(BaseModel):
    user_id: str
    date: date
    tasks_completed: int
    tasks_planned: int
    accuracy: float
    study_hours: float
    mock_interview_score: float = 0.0


class WeeklyAnalyticsRequest(BaseModel):
    user_id: str


class WeeklyAnalyticsResponse(BaseModel):
    tasks_completion_rate: float
    avg_accuracy: float
    avg_study_hours: float
    avg_mock_interview: float
    interview_readiness_score: float


class ReplanRequest(BaseModel):
    user_id: str
    old_problems_per_day: int
    completed_problems: int
    planned_problems: int


class ReplanResponse(BaseModel):
    old_plan: str
    updated_plan: str


class InterviewPredictRequest(BaseModel):
    practice_accuracy: float
    mock_interview_score: float
    task_completion_rate: float


class InterviewPredictResponse(BaseModel):
    success_probability: float


class TodoListRequest(BaseModel):
    user_id: str
    date: date


class TodoCreateRequest(BaseModel):
    user_id: str
    date: date
    text: str = Field(..., min_length=1, max_length=140)


class TodoUpdateRequest(BaseModel):
    user_id: str
    todo_id: str
    done: bool


class TodoDeleteRequest(BaseModel):
    user_id: str
    todo_id: str


class TodoItem(BaseModel):
    id: str
    text: str
    done: bool


class TodoListResponse(BaseModel):
    items: List[TodoItem]


class CareerInsightsRequest(BaseModel):
    github_username: Optional[str] = None
    leetcode_username: Optional[str] = None
    atcoder_username: Optional[str] = None
    codeforces_username: Optional[str] = None
    codechef_username: Optional[str] = None


class GithubInsights(BaseModel):
    username: str
    display_name: str
    profile_url: str
    avatar_url: str
    bio: str
    public_repos: int
    followers: int
    following: int
    total_stars: int
    total_forks: int
    top_languages: List[str]
    repo_updates_last_30_days: int
    push_events_last_100: int
    contribution_total_last_year: int
    activity_heatmap: List[Dict[str, int | str]]


class LeetCodeInsights(BaseModel):
    username: str
    total_solved: int
    easy_solved: int
    medium_solved: int
    hard_solved: int
    ranking: int
    top_topic_tags: List[str]
    top_languages: List[str]


class AtCoderInsights(BaseModel):
    username: str
    profile_url: str
    rating: int
    problems_solved: int


class CodeforcesInsights(BaseModel):
    username: str
    profile_url: str
    rating: int
    max_rating: int
    rank: str
    max_rank: str
    problems_solved: int


class CodeChefInsights(BaseModel):
    username: str
    profile_url: str
    rating: int
    problems_solved: int


class CareerInsightsResponse(BaseModel):
    github: Optional[GithubInsights] = None
    leetcode: Optional[LeetCodeInsights] = None
    atcoder: Optional[AtCoderInsights] = None
    codeforces: Optional[CodeforcesInsights] = None
    codechef: Optional[CodeChefInsights] = None
    placement_insights: List[str]
    errors: List[str] = []
