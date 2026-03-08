"""
Interview router — mounted as /api/interview on the main FastAPI app.
Wraps the resume_agent backend logic (interview_agent, ats_score, etc.)
exposing the same API contract the React frontend expects.
"""

import time
import traceback
from pathlib import Path
import shutil

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

try:
    from app.analysis.eye_contact import analyze_eye_contact
    from app.analysis.report_generator import generate_report as generate_speaking_report
    from app.analysis.speech_analysis import analyze_speech
    from app.ats_score import calculate_ats_score
    from app.domain_detector import detect_domain
    from app.interview_agent import InterviewAgent
    from app.mssql_store import (
        insert_interview_turn,
        update_session_media_paths,
        upsert_final_results,
        upsert_interview_session,
    )
    from app.resume_parser import parse_resume
    from app.sentiment_analysis import SentimentAnalyzer
except ModuleNotFoundError:
    from analysis.eye_contact import analyze_eye_contact
    from analysis.report_generator import generate_report as generate_speaking_report
    from analysis.speech_analysis import analyze_speech
    from ats_score import calculate_ats_score
    from domain_detector import detect_domain
    from interview_agent import InterviewAgent
    from mssql_store import (
        insert_interview_turn,
        update_session_media_paths,
        upsert_final_results,
        upsert_interview_session,
    )
    from resume_parser import parse_resume
    from sentiment_analysis import SentimentAnalyzer

router = APIRouter(prefix="/api/interview", tags=["interview"])

UPLOAD_DIR = Path(__file__).resolve().parent.parent / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

INTERVIEW_FLOW = [
    "candidate_introduction",
    "resume_project_discussion",
    "core_technical_questions",
    "coding_problem_solving",
    "system_architecture_discussion",
    "scenario_based_questions",
    "candidate_questions",
    "interview_evaluation",
    "round_end",
]

MEDIA_DIR = Path(__file__).resolve().parent.parent / "interview_sessions" / "media"
MEDIA_DIR.mkdir(parents=True, exist_ok=True)

STAGE_TITLES = {
    "candidate_introduction": "Candidate Introduction",
    "resume_project_discussion": "Resume & Project Discussion",
    "core_technical_questions": "Core Technical Questions",
    "coding_problem_solving": "Coding / Problem Solving",
    "system_architecture_discussion": "System / Architecture Discussion",
    "scenario_based_questions": "Scenario-Based Questions",
    "candidate_questions": "Candidate Questions",
    "interview_evaluation": "Interview Evaluation",
    "round_end": "Round End",
}

TECHNICAL_STAGES = {
    "resume_project_discussion",
    "core_technical_questions",
    "coding_problem_solving",
    "system_architecture_discussion",
    "scenario_based_questions",
}

interview_agent = InterviewAgent()
sentiment_analyzer = SentimentAnalyzer()


@router.get("/health")
def health() -> dict:
    return {"status": "ok"}


@router.post("/upload-and-analyze")
async def upload_and_analyze(
    resume: UploadFile = File(...),
    job_description: str = Form(...),
    language: str = Form("en-IN"),
) -> dict:
    if not resume.filename or not resume.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Please upload a PDF resume.")

    file_path = UPLOAD_DIR / resume.filename
    with open(file_path, "wb") as destination:
        destination.write(await resume.read())

    resume_text = parse_resume(str(file_path))
    ats = calculate_ats_score(resume_text, job_description)
    domain = detect_domain(resume_text, job_description)

    session = interview_agent.create_session(
        language=language,
        domain=domain,
        resume_text=resume_text,
        job_description=job_description,
        ats_score=ats["ats_score"],
        matched_keywords=ats["matched_keywords"],
        missing_keywords=ats["missing_keywords"],
    )
    first_stage = INTERVIEW_FLOW[0]
    question = interview_agent.generate_stage_question(session, first_stage)
    session.current_stage = first_stage
    session.current_question = question
    interview_agent._save_session(session)
    # Persist interview lifecycle data in MSSQL (no auth credentials are stored).
    upsert_interview_session(session)

    return {
        "session_id": session.session_id,
        "ats_score": ats["ats_score"],
        "matched_keywords": ats["matched_keywords"][:20],
        "missing_keywords": ats["missing_keywords"][:20],
        "domain": domain,
        "current_question": question,
        "stage": first_stage,
    }


@router.post("/answer")
def submit_answer(payload: dict) -> dict:
    import sys
    print(f"[ANSWER] payload={payload}", file=sys.stderr, flush=True)
    session_id = payload.get("session_id", "")
    answer = payload.get("answer", "")

    try:
        session = interview_agent.get_session(session_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error

    try:
        if not session.current_question:
            session.current_question = interview_agent.generate_stage_question(
                session, session.current_stage
            )

        asked_question = session.current_question
        if session.current_stage == "candidate_introduction":
            evaluation = interview_agent.evaluate_intro_answer(answer)
        else:
            evaluation = interview_agent.evaluate_answer(session, asked_question, answer)

        technical_score = int(evaluation.get("technical_score", 5))
        clarity_score = int(evaluation.get("clarity_score", 5))

        sentiment = sentiment_analyzer.analyze(answer)

        session.history.append(
            {
                "stage": session.current_stage,
                "question": asked_question,
                "answer": answer,
                "evaluation": evaluation,
                "sentiment": sentiment,
            }
        )
        session.communication_scores.append(clarity_score)
        insert_interview_turn(
            session_id=session.session_id,
            stage=session.current_stage,
            question=asked_question,
            answer=answer,
            evaluation=evaluation,
            sentiment=sentiment,
        )

        if session.current_stage in TECHNICAL_STAGES:
            interview_agent.update_difficulty(session, technical_score)
            session.technical_scores.append(technical_score)

        next_stage = _next_stage(session.current_stage)
        if next_stage in ("interview_evaluation", "round_end"):
            session.current_stage = next_stage
            session.current_question = None
            interview_agent._save_session(session)
            upsert_interview_session(session)
            return {
                "stage": next_stage,
                "evaluation": evaluation,
                "sentiment": sentiment,
                "final_report": _build_report(session),
            }

        next_question = interview_agent.generate_stage_question(
            session=session,
            stage=next_stage,
            last_answer=answer,
            last_evaluation=evaluation,
        )
        session.current_stage = next_stage
        session.current_question = next_question
        interview_agent._save_session(session)
        upsert_interview_session(session)

        current_index = INTERVIEW_FLOW.index(next_stage)
        remaining = max(0, len(INTERVIEW_FLOW) - current_index - 2)

        return {
            "stage": next_stage,
            "evaluation": evaluation,
            "sentiment": sentiment,
            "next_question": next_question,
            "remaining": remaining,
        }
    except Exception as exc:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/session-media")
async def save_session_media(
    session_id: str = Form(...),
    video: UploadFile = File(...),
    audio: UploadFile = File(...),
) -> dict:
    """Persist interview recording artifacts for a given session."""
    try:
        # Validate session exists
        interview_agent.get_session(session_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error

    session_dir = MEDIA_DIR / session_id
    session_dir.mkdir(parents=True, exist_ok=True)

    video_ext = Path(video.filename or "interview_video.webm").suffix or ".webm"
    audio_ext = Path(audio.filename or "interview_audio.webm").suffix or ".webm"

    video_path = session_dir / f"interview_video{video_ext}"
    audio_path = session_dir / f"interview_audio{audio_ext}"

    with open(video_path, "wb") as vf:
        shutil.copyfileobj(video.file, vf)
    with open(audio_path, "wb") as af:
        shutil.copyfileobj(audio.file, af)

    update_session_media_paths(
        session_id=session_id,
        video_path=str(video_path),
        audio_path=str(audio_path),
    )

    return {
        "saved": True,
        "session_id": session_id,
        "video_path": str(video_path),
        "audio_path": str(audio_path),
    }


@router.get("/final-report/{session_id}")
def get_final_report(session_id: str) -> dict:
    try:
        session = interview_agent.get_session(session_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return _build_report(session)


@router.get("/final-results/{session_id}")
def get_final_results(session_id: str) -> dict:
    """Return combined interview skill report + speaking evaluator report."""
    try:
        session = interview_agent.get_session(session_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error

    interview_report = _build_report(session)
    session_dir = MEDIA_DIR / session_id

    video_file = None
    audio_file = None
    if session_dir.exists():
        video_candidates = sorted(session_dir.glob("interview_video*"))
        audio_candidates = sorted(session_dir.glob("interview_audio*"))
        if video_candidates:
            video_file = video_candidates[0]
        if audio_candidates:
            audio_file = audio_candidates[0]

    if not video_file or not audio_file:
        upsert_final_results(
            session_id=session_id,
            interview_report=interview_report,
            speaking_report=None,
            speaking_status="media-not-found",
            speaking_error=None,
        )
        return {
            "session_id": session_id,
            "interview_report": interview_report,
            "speaking_report": None,
            "speaking_status": "media-not-found",
            "media": {
                "video_path": str(video_file) if video_file else None,
                "audio_path": str(audio_file) if audio_file else None,
            },
        }

    try:
        eye_data = analyze_eye_contact(str(video_file))
        speech_data = analyze_speech(str(audio_file))
        speaking_report = generate_speaking_report(eye_data, speech_data)
        upsert_final_results(
            session_id=session_id,
            interview_report=interview_report,
            speaking_report=speaking_report,
            speaking_status="ok",
            speaking_error=None,
        )
        return {
            "session_id": session_id,
            "interview_report": interview_report,
            "speaking_report": speaking_report,
            "speaking_status": "ok",
            "media": {
                "video_path": str(video_file),
                "audio_path": str(audio_file),
            },
        }
    except Exception as exc:
        upsert_final_results(
            session_id=session_id,
            interview_report=interview_report,
            speaking_report=None,
            speaking_status="error",
            speaking_error=str(exc),
        )
        return {
            "session_id": session_id,
            "interview_report": interview_report,
            "speaking_report": None,
            "speaking_status": "error",
            "speaking_error": str(exc),
            "media": {
                "video_path": str(video_file),
                "audio_path": str(audio_file),
            },
        }


# ── helpers ────────────────────────────────────────────────────────────────


def _build_report(session) -> dict:
    total_duration_seconds = int(time.time() - session.started_at)
    avg_technical = round(
        sum(session.technical_scores) / max(1, len(session.technical_scores)), 2
    )
    avg_communication = round(
        sum(session.communication_scores)
        / max(1, len(session.communication_scores)),
        2,
    )

    all_strengths: list[str] = []
    all_missing: list[str] = []
    all_reco: list[str] = []
    leadership = []
    stress = []
    clarity = []
    stage_breakdown = {
        STAGE_TITLES[k]: []
        for k in INTERVIEW_FLOW
        if k in STAGE_TITLES and k not in ("interview_evaluation", "round_end")
    }

    for item in session.history:
        evaluation = item["evaluation"]
        all_strengths.extend(evaluation.get("strengths", []))
        all_missing.extend(evaluation.get("missing_concepts", []))
        all_reco.extend(evaluation.get("learning_recommendations", []))
        sentiment = item["sentiment"]
        leadership.append(sentiment.get("leadership", "medium"))
        stress.append(sentiment.get("stress_handling", "medium"))
        clarity.append(sentiment.get("communication_clarity", "medium"))

        detail = {
            "question": item.get("question", ""),
            "answer_excerpt": item.get("answer", "")[:220],
            "technical_score": evaluation.get("technical_score", 0),
            "clarity_score": evaluation.get("clarity_score", 0),
            "strengths": evaluation.get("strengths", []),
            "missing_concepts": evaluation.get("missing_concepts", []),
            "recommendations": evaluation.get("learning_recommendations", []),
            "sentiment": sentiment,
        }
        stage_key = STAGE_TITLES.get(item.get("stage", ""))
        if stage_key and stage_key in stage_breakdown:
            stage_breakdown[stage_key].append(detail)

    confidence_level = (
        "High"
        if avg_communication >= 7
        else "Medium"
        if avg_communication >= 5
        else "Low"
    )
    overall_readiness = (
        "Strong Match"
        if session.ats_score >= 75 and avg_technical >= 7
        else "Moderate Match"
        if session.ats_score >= 50 and avg_technical >= 5
        else "Needs Improvement"
    )

    return {
        "ATS Score": session.ats_score,
        "Matched Keywords": session.matched_keywords[:25],
        "Missing Keywords": session.missing_keywords[:25],
        "Detected Domain": session.domain,
        "Technical Knowledge Score": avg_technical,
        "Communication Score": avg_communication,
        "Confidence Level": confidence_level,
        "Overall Readiness": overall_readiness,
        "Strengths": sorted(set(all_strengths))[:8],
        "Weak Areas": sorted(set(all_missing))[:8],
        "Recommended Learning Topics": sorted(set(all_reco))[:8],
        "Psychometric Traits": {
            "Leadership": _majority(leadership),
            "Stress Handling": _majority(stress),
            "Team Collaboration": _majority(clarity),
        },
        "Detailed Interview Rounds": stage_breakdown,
        "Interview Summary": {
            "Total Questions Answered": len(session.history),
            "Interview Duration Seconds": total_duration_seconds,
            "Interview Duration Minutes": round(total_duration_seconds / 60, 2),
        },
    }


def _next_stage(current_stage: str) -> str:
    if current_stage not in INTERVIEW_FLOW:
        return "round_end"
    index = INTERVIEW_FLOW.index(current_stage)
    if index >= len(INTERVIEW_FLOW) - 1:
        return "round_end"
    return INTERVIEW_FLOW[index + 1]


def _majority(values: list[str]) -> str:
    if not values:
        return "medium"
    return max(set(values), key=values.count)
