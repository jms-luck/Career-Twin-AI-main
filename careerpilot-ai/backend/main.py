from __future__ import annotations

import os
import sys

# Support direct execution (python backend/main.py) by making package imports resolvable.
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    __package__ = "backend"

from statistics import mean

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from .api.profile_routes import router as profile_router
from .api.skill_routes import router as skill_router
from .api.roadmap_routes import router as roadmap_router
from .api.interview_routes import router as interview_router

from .models import (
    CareerInsightsRequest,
    CareerInsightsResponse,
    DailyPlanRequest,
    DailyPlanResponse,
    InterviewPredictRequest,
    InterviewPredictResponse,
    ProgressLogRequest,
    ReplanRequest,
    ReplanResponse,
    ResumeRequest,
    ResumeUploadAnalysisResponse,
    SkillExtractionResponse,
    SkillGapRequest,
    SkillGapResponse,
    WeeklyAnalyticsRequest,
    WeeklyAnalyticsResponse,
    RoadmapRequest,
    RoadmapResponse,
    TodoCreateRequest,
    TodoDeleteRequest,
    TodoItem,
    TodoListRequest,
    TodoListResponse,
    TodoUpdateRequest,
)
from .career_insights import (
    build_placement_insights,
    fetch_atcoder_insights,
    fetch_codechef_insights,
    fetch_codeforces_insights,
    fetch_github_insights,
    fetch_leetcode_insights,
)
from .planner import generate_daily_plan, generate_replan, predict_success
from .resume_parser import detect_domains_from_text, extract_skills_from_text, extract_text_from_resume_file
from .roadmap import build_roadmap
from .skill_analyzer import calculate_gap_scores, calculate_readiness, get_required_weights, normalize_role
from .storage import (
    add_progress,
    clear_todos_for_date,
    create_todos_from_roadmap,
    create_todo,
    delete_todo,
    get_user_progress,
    list_todos,
    save_generated_roadmap,
    update_todo,
)


app = FastAPI(title="CareerPilot AI Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# New modular CareerBloom APIs (agentic flow).
app.include_router(profile_router)
app.include_router(skill_router)
app.include_router(roadmap_router)
app.include_router(interview_router)


@app.get("/")
def health() -> dict:
    return {"status": "ok", "service": "careerpilot-ai"}


@app.post("/extract-skills", response_model=SkillExtractionResponse)
def extract_skills(req: ResumeRequest) -> SkillExtractionResponse:
    return SkillExtractionResponse(skills_detected=extract_skills_from_text(req.resume_text))


@app.post("/resume/upload-analyze", response_model=ResumeUploadAnalysisResponse)
async def resume_upload_analyze(file: UploadFile = File(...)) -> ResumeUploadAnalysisResponse:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing resume filename")

    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded resume is empty")

    try:
        extracted_text = extract_text_from_resume_file(file.filename, data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse resume: {exc}") from exc

    return ResumeUploadAnalysisResponse(
        extracted_text=extracted_text,
        skills_detected=extract_skills_from_text(extracted_text),
        domains_detected=detect_domains_from_text(extracted_text),
    )


@app.post("/skill-gap", response_model=SkillGapResponse)
def skill_gap(req: SkillGapRequest) -> SkillGapResponse:
    required = get_required_weights(req.company, req.role)
    gaps = calculate_gap_scores(req.user_scores, required)
    readiness = calculate_readiness(req.user_scores, required)

    return SkillGapResponse(
        normalized_role=normalize_role(req.company, req.role),
        user_scores=req.user_scores,
        required_weights=required,
        gap_scores=gaps,
        readiness_score=readiness,
    )


@app.post("/generate-roadmap", response_model=RoadmapResponse)
def generate_roadmap(req: RoadmapRequest) -> RoadmapResponse:
    roadmap = build_roadmap(req.skills, req.weeks)

    saved = False
    todos_created = 0
    try:
        save_generated_roadmap(req.user_id, req.company, req.role, req.weeks, roadmap)
        saved = True
        todos_created = create_todos_from_roadmap(req.user_id, roadmap)
    except RuntimeError:
        # Keep roadmap generation available even if persistence temporarily fails.
        saved = False
        todos_created = 0

    return RoadmapResponse(
        roadmap=roadmap,
        roadmap_saved=saved,
        todos_created=todos_created,
    )


@app.post("/daily-plan", response_model=DailyPlanResponse)
def daily_plan(req: DailyPlanRequest) -> DailyPlanResponse:
    return DailyPlanResponse(**generate_daily_plan(req.day_number, req.gap_scores))


@app.post("/progress")
def progress(req: ProgressLogRequest) -> dict:
    try:
        add_progress(req.model_dump())
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"saved": True}


@app.post("/weekly-analytics", response_model=WeeklyAnalyticsResponse)
def weekly_analytics(req: WeeklyAnalyticsRequest) -> WeeklyAnalyticsResponse:
    try:
        records = get_user_progress(req.user_id)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if not records:
        return WeeklyAnalyticsResponse(
            tasks_completion_rate=0.0,
            avg_accuracy=0.0,
            avg_study_hours=0.0,
            avg_mock_interview=0.0,
            interview_readiness_score=0.0,
        )

    completion_rates = [
        (r["tasks_completed"] / r["tasks_planned"] * 100.0) if r["tasks_planned"] else 0.0
        for r in records
    ]
    avg_accuracy = mean(r["accuracy"] for r in records)
    avg_hours = mean(r["study_hours"] for r in records)
    avg_mock = mean(r["mock_interview_score"] for r in records)
    completion = mean(completion_rates)
    readiness = max(0.0, min(100.0, 0.4 * completion + 0.35 * avg_accuracy + 0.25 * avg_mock))

    return WeeklyAnalyticsResponse(
        tasks_completion_rate=round(completion, 2),
        avg_accuracy=round(avg_accuracy, 2),
        avg_study_hours=round(avg_hours, 2),
        avg_mock_interview=round(avg_mock, 2),
        interview_readiness_score=round(readiness, 2),
    )


@app.post("/adaptive-replan", response_model=ReplanResponse)
def adaptive_replan(req: ReplanRequest) -> ReplanResponse:
    return ReplanResponse(
        **generate_replan(req.old_problems_per_day, req.completed_problems, req.planned_problems)
    )


@app.post("/predict-success", response_model=InterviewPredictResponse)
def predict(req: InterviewPredictRequest) -> InterviewPredictResponse:
    probability = predict_success(req.practice_accuracy, req.mock_interview_score, req.task_completion_rate)
    return InterviewPredictResponse(success_probability=probability)


@app.post("/todos/list", response_model=TodoListResponse)
def todos_list(req: TodoListRequest) -> TodoListResponse:
    try:
        items = list_todos(req.user_id, req.date)
        return TodoListResponse(items=[TodoItem(**item) for item in items])
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/todos/create", response_model=TodoItem)
def todos_create(req: TodoCreateRequest) -> TodoItem:
    try:
        item = create_todo(req.user_id, req.date, req.text)
        return TodoItem(**item)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/todos/update")
def todos_update(req: TodoUpdateRequest) -> dict:
    try:
        update_todo(req.user_id, req.todo_id, req.done)
        return {"updated": True}
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/todos/delete")
def todos_delete(req: TodoDeleteRequest) -> dict:
    try:
        delete_todo(req.user_id, req.todo_id)
        return {"deleted": True}
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/todos/clear-date")
def todos_clear_date(req: TodoListRequest) -> dict:
    try:
        clear_todos_for_date(req.user_id, req.date)
        return {"cleared": True}
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/career-insights", response_model=CareerInsightsResponse)
def career_insights(req: CareerInsightsRequest) -> CareerInsightsResponse:
    github_data = None
    leetcode_data = None
    atcoder_data = None
    codeforces_data = None
    codechef_data = None
    errors = []

    if req.github_username:
        try:
            github_data = fetch_github_insights(req.github_username)
        except Exception as exc:
            errors.append(f"GitHub: {exc}")

    if req.leetcode_username:
        try:
            leetcode_data = fetch_leetcode_insights(req.leetcode_username)
        except Exception as exc:
            errors.append(f"LeetCode: {exc}")

    if req.atcoder_username:
        try:
            atcoder_data = fetch_atcoder_insights(req.atcoder_username)
        except Exception as exc:
            errors.append(f"AtCoder: {exc}")

    if req.codeforces_username:
        try:
            codeforces_data = fetch_codeforces_insights(req.codeforces_username)
        except Exception as exc:
            errors.append(f"Codeforces: {exc}")

    if req.codechef_username:
        try:
            codechef_data = fetch_codechef_insights(req.codechef_username)
        except Exception as exc:
            errors.append(f"CodeChef: {exc}")

    return CareerInsightsResponse(
        github=github_data,
        leetcode=leetcode_data,
        atcoder=atcoder_data,
        codeforces=codeforces_data,
        codechef=codechef_data,
        placement_insights=build_placement_insights(github_data, leetcode_data),
        errors=errors,
    )
