import json
import os
import re
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

try:
    import redis
except ImportError:
    redis = None  # type: ignore[assignment]

from openai import AzureOpenAI


LANGUAGE_LABELS = {
    "en-IN": "English",
    "hi-IN": "Hindi",
    "ta-IN": "Tamil",
    "te-IN": "Telugu",
}

INTRO_QUESTIONS = {
    "en-IN": "Hi, thanks for joining today. To get started, could you introduce yourself and briefly walk me through your recent experience?",
    "hi-IN": "नमस्ते, इंटरव्यू में आपका स्वागत है। कृपया अपना परिचय दें और अपने हाल के अनुभव के बारे में संक्षेप में बताएं।",
    "ta-IN": "வணக்கம், நேர்முகத் தேர்விற்கு வரவேற்கிறோம். தயவுசெய்து உங்களை அறிமுகப்படுத்தி, உங்கள் சமீபத்திய அனுபவத்தை சுருக்கமாக கூறுங்கள்.",
    "te-IN": "హలో, ఇంటర్వ్యూకి స్వాగతం. దయచేసి మీ గురించి పరిచయం చేసుకుని, మీ తాజా అనుభవాన్ని సంక్షిప్తంగా వివరించండి.",
}

STAGE_FOCUS = {
    "candidate_introduction": "candidate introduction and role-fit summary",
    "resume_project_discussion": "resume walkthrough and project ownership discussion",
    "core_technical_questions": "core technical depth for the role",
    "coding_problem_solving": "coding and problem-solving approach",
    "system_architecture_discussion": "system design and architecture decisions",
    "scenario_based_questions": "real-world scenario handling and decision making",
    "candidate_questions": "candidate asks questions about role/team",
}


@dataclass
class InterviewSession:
    session_id: str
    language: str
    domain: str
    resume_text: str
    job_description: str
    ats_score: int = 0
    matched_keywords: list[str] = field(default_factory=list)
    missing_keywords: list[str] = field(default_factory=list)
    technical_round: int = 0
    psychometric_round: int = 0
    difficulty: str = "medium"
    current_stage: str = "technical"
    current_question: str | None = None
    started_at: float = field(default_factory=time.time)
    history: list[dict] = field(default_factory=list)
    technical_scores: list[int] = field(default_factory=list)
    communication_scores: list[int] = field(default_factory=list)


class InterviewAgent:
    _REDIS_PREFIX = "interview_session:"
    _SESSIONS_DIR = Path(__file__).resolve().parent.parent / "interview_sessions"

    def __init__(self) -> None:
        self.sessions: dict[str, InterviewSession] = {}
        self.client = self._build_client()
        self.model = os.getenv("AZURE_DEPLOYMENT", "gpt-4o")
        self._redis = None
        if redis is not None:
            try:
                url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
                pool = redis.ConnectionPool.from_url(url, decode_responses=True)
                self._redis = redis.Redis(connection_pool=pool)
                self._redis.ping()
            except Exception:
                self._redis = None
        # Ensure file-based fallback directory exists
        self._SESSIONS_DIR.mkdir(parents=True, exist_ok=True)

    # ── Persistence helpers ───────────────────────────────────────────────────

    def _save_session(self, session: InterviewSession) -> None:
        """Persist session to Redis or JSON file."""
        self.sessions[session.session_id] = session
        data = json.dumps(asdict(session), ensure_ascii=False)
        if self._redis is not None:
            try:
                self._redis.set(
                    f"{self._REDIS_PREFIX}{session.session_id}", data, ex=86400
                )
                return
            except Exception:
                pass
        # File-based fallback
        try:
            path = self._SESSIONS_DIR / f"{session.session_id}.json"
            path.write_text(data, encoding="utf-8")
        except Exception:
            pass

    def _load_session(self, session_id: str) -> InterviewSession | None:
        """Load session from in-memory cache, Redis, or JSON file."""
        if session_id in self.sessions:
            return self.sessions[session_id]
        # Try Redis
        if self._redis is not None:
            try:
                raw = self._redis.get(f"{self._REDIS_PREFIX}{session_id}")
                if raw is not None:
                    session = InterviewSession(**json.loads(raw))
                    self.sessions[session_id] = session
                    return session
            except Exception:
                pass
        # Try file fallback
        try:
            path = self._SESSIONS_DIR / f"{session_id}.json"
            if path.exists():
                data = json.loads(path.read_text(encoding="utf-8"))
                session = InterviewSession(**data)
                self.sessions[session_id] = session
                return session
        except Exception:
            pass
        return None

    @staticmethod
    def _build_client() -> AzureOpenAI | None:
        endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
        api_key = os.getenv("AZURE_OPENAI_API_KEY")
        api_version = os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-15-preview")
        if not endpoint or not api_key:
            return None
        return AzureOpenAI(azure_endpoint=endpoint, api_key=api_key, api_version=api_version)

    def create_session(
        self,
        language: str,
        domain: str,
        resume_text: str,
        job_description: str,
        ats_score: int = 0,
        matched_keywords: list[str] | None = None,
        missing_keywords: list[str] | None = None,
    ) -> InterviewSession:
        session_id = str(uuid.uuid4())
        session = InterviewSession(
            session_id=session_id,
            language=language,
            domain=domain,
            resume_text=resume_text,
            job_description=job_description,
            ats_score=ats_score,
            matched_keywords=matched_keywords or [],
            missing_keywords=missing_keywords or [],
        )
        self._save_session(session)
        return session

    def get_session(self, session_id: str) -> InterviewSession:
        session = self._load_session(session_id)
        if session is None:
            raise ValueError("Invalid session_id")
        return session

    def generate_technical_question(self, session: InterviewSession) -> str:
        language_name = LANGUAGE_LABELS.get(session.language, "English")
        asked_questions = [item.get("question", "") for item in session.history if item.get("stage") == "technical"]
        resume_anchors = self._extract_resume_anchors(session.resume_text)
        jd_gaps = session.missing_keywords[:8]
        jd_matched = session.matched_keywords[:8]
        fallback_jd_focus = jd_gaps or jd_matched or [session.domain]

        if self.client is None:
            return self._normalize_question(
                self._fallback_question(session, asked_questions, resume_anchors, fallback_jd_focus)
            )

        # Send full resume (capped) so LLM asks deep, specific questions
        resume_for_prompt = session.resume_text[:6000] if len(session.resume_text) > 6000 else session.resume_text

        prompt = (
            "You are a warm, professional HR interviewer who has thoroughly read the candidate's full resume. "
            f"Ask exactly one {session.difficulty} technical question for {session.domain} in {language_name}. "
            "The question must reference SPECIFIC details from the resume — a project name, technology, metric, "
            "company, responsibility, or achievement that the candidate actually listed. "
            "Connect it to a JD requirement or gap. "
            "Use natural spoken language (not textbook style), keep it concise, and avoid robotic phrasing. "
            "Do not use numbering, bullet points, or labels like 'Question:'. "
            "Sound conversational, like a real interview. "
            "Ask exactly one question sentence. "
            f"\n\n--- FULL RESUME ---\n{resume_for_prompt}\n--- END RESUME ---\n\n"
            f"JD gap/requirement focus (prefer first): {fallback_jd_focus}. "
            f"Do not repeat previously asked questions: {asked_questions}."
        )
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": "You conduct adaptive technical interviews."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.7,
        )
        question = (response.choices[0].message.content or "").strip()
        if not question or question in asked_questions:
            return self._normalize_question(
                self._fallback_question(session, asked_questions, resume_anchors, fallback_jd_focus)
            )
        return self._normalize_question(question)

    def generate_stage_question(
        self,
        session: InterviewSession,
        stage: str,
        last_answer: str = "",
        last_evaluation: dict | None = None,
    ) -> str:
        if stage == "candidate_introduction":
            return self.generate_intro_question(session)

        if stage == "candidate_questions":
            return self._normalize_question(
                "Before we close, what questions do you have for me about this role, team, or expectations?"
            )

        if stage == "interview_evaluation":
            return self._normalize_question(
                "Thank you for your responses. I will now evaluate your interview and share your final assessment."
            )

        asked_questions = [item.get("question", "") for item in session.history]
        resume_anchors = self._extract_resume_anchors(session.resume_text)
        jd_gaps = session.missing_keywords[:8]
        jd_matched = session.matched_keywords[:8]
        fallback_jd_focus = jd_gaps or jd_matched or [session.domain]
        focus = STAGE_FOCUS.get(stage, "technical interview")
        language_name = LANGUAGE_LABELS.get(session.language, "English")
        clarity_score = int((last_evaluation or {}).get("clarity_score", 6))
        technical_score = int((last_evaluation or {}).get("technical_score", 6))

        if self.client is None:
            return self._normalize_question(
                self._fallback_stage_question(
                    session=session,
                    stage=stage,
                    asked_questions=asked_questions,
                    resume_anchors=resume_anchors,
                    jd_focus=fallback_jd_focus,
                )
            )

        # Send full resume (capped) so LLM asks deep, specific questions
        resume_for_prompt = session.resume_text[:6000] if len(session.resume_text) > 6000 else session.resume_text

        prompt = (
            "You are a warm, professional HR interviewer who has thoroughly read the candidate's full resume. "
            f"Ask exactly one interview question in {language_name} for stage: {focus}. "
            "The question must reference SPECIFIC details from the resume — a project name, technology, metric, "
            "company, responsibility, or achievement that the candidate actually listed. "
            "Also tie the question to one JD requirement or gap focus. "
            "Use natural spoken language and keep it concise. "
            "Do not use numbering, bullet points, or labels. Ask exactly one question sentence. "
            f"Role domain: {session.domain}. Current difficulty: {session.difficulty}. "
            f"\n\n--- FULL RESUME ---\n{resume_for_prompt}\n--- END RESUME ---\n\n"
            f"JD focus: {fallback_jd_focus}. "
            f"Previous answer (for continuity): {last_answer[:500]}. "
            f"Previous evaluation cues: technical_score={technical_score}, clarity_score={clarity_score}. "
            f"Do not repeat previously asked questions: {asked_questions}."
        )
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": "You conduct realistic structured interviews."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.7,
        )
        question = (response.choices[0].message.content or "").strip()
        if not question or question in asked_questions:
            return self._normalize_question(
                self._fallback_stage_question(
                    session=session,
                    stage=stage,
                    asked_questions=asked_questions,
                    resume_anchors=resume_anchors,
                    jd_focus=fallback_jd_focus,
                )
            )
        return self._normalize_question(question)

    def generate_intro_question(self, session: InterviewSession) -> str:
        return self._normalize_question(INTRO_QUESTIONS.get(session.language, INTRO_QUESTIONS["en-IN"]))

    def generate_psychometric_question(
        self,
        session: InterviewSession,
        last_answer: str = "",
        last_evaluation: dict | None = None,
    ) -> str:
        asked_questions = [
            item.get("question", "")
            for item in session.history
            if item.get("stage") == "psychometric"
        ]
        clarity_score = int((last_evaluation or {}).get("clarity_score", 5))
        leadership_hint = ""
        if last_evaluation:
            strengths = " ".join(last_evaluation.get("strengths", []))
            leadership_hint = strengths[:300]

        if self.client is None:
            return self._normalize_question(
                self._fallback_dynamic_psychometric(last_answer, asked_questions, clarity_score)
            )

        prompt = (
            "You are a realistic human HR interviewer. Ask exactly one behavioral/psychometric follow-up question "
            "that is dynamically based on the candidate's previous response. "
            "Focus on one of: ownership, collaboration, conflict handling, communication, adaptability, "
            "learning mindset, decision-making under pressure. "
            "The question must be concise, natural, and conversational. Avoid repeating prior questions. "
            "Do not use numbering, bullet points, or labels like 'Question:'. "
            f"Interview language: {LANGUAGE_LABELS.get(session.language, 'English')}. "
            f"Candidate previous answer: {last_answer[:700]}. "
            f"Evaluation cues: clarity_score={clarity_score}, strengths_hint={leadership_hint}. "
            f"Previously asked psychometric questions: {asked_questions}."
        )
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": "You conduct adaptive HR interviews."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.7,
        )
        question = (response.choices[0].message.content or "").strip()
        if not question or question in asked_questions:
            return self._normalize_question(
                self._fallback_dynamic_psychometric(last_answer, asked_questions, clarity_score)
            )
        return self._normalize_question(question)

    def generate_adaptive_followup_question(
        self,
        session: InterviewSession,
        last_answer: str,
        last_stage: str,
        last_evaluation: dict,
    ) -> tuple[str, str]:
        technical_score = int(last_evaluation.get("technical_score", 5))
        clarity_score = int(last_evaluation.get("clarity_score", 5))

        next_stage = "technical" if (technical_score < 6 or last_stage == "technical") else "psychometric"
        if clarity_score < 5 and last_stage != "technical":
            next_stage = "psychometric"

        if next_stage == "technical":
            self.update_difficulty(session, technical_score)
            return self.generate_technical_question(session), "technical"

        question = self.generate_psychometric_question(session, last_answer, last_evaluation)
        return question, "psychometric"

    def evaluate_answer(self, session: InterviewSession, question: str, answer: str) -> dict:
        if self.client is None:
            return self._fallback_evaluation(answer)

        rubric = (
            "Evaluate candidate answer against their resume and the question asked. Return strict JSON with keys: "
            "technical_score (0-10 int), clarity_score (0-10 int), strengths (array), "
            "missing_concepts (array), learning_recommendations (array)."
        )
        resume_snippet = session.resume_text[:3000]
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": rubric},
                {
                    "role": "user",
                    "content": f"Domain: {session.domain}\nResume:\n{resume_snippet}\n\nQuestion: {question}\nAnswer: {answer}",
                },
            ],
            temperature=0.2,
        )
        payload = response.choices[0].message.content or "{}"
        return self._safe_parse(payload)

    @staticmethod
    def evaluate_intro_answer(answer: str) -> dict:
        word_count = len(answer.split())
        clarity_score = 4 if word_count < 15 else 6 if word_count < 40 else 8
        confidence = "good confidence" if word_count >= 30 else "basic confidence"
        return {
            "technical_score": 0,
            "clarity_score": clarity_score,
            "strengths": ["Provided a self-introduction", confidence],
            "missing_concepts": ["Could include stronger role impact and achievements"],
            "learning_recommendations": ["Use a concise intro: role, experience, strengths, and one key achievement."],
        }

    def update_difficulty(self, session: InterviewSession, technical_score: int) -> None:
        if technical_score >= 8:
            session.difficulty = "advanced"
        elif technical_score <= 4:
            session.difficulty = "fundamental"
        else:
            session.difficulty = "medium"

    @staticmethod
    def _safe_parse(payload: str) -> dict:
        try:
            return json.loads(payload)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", payload, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group(0))
                except json.JSONDecodeError:
                    pass
        return {
            "technical_score": 5,
            "clarity_score": 5,
            "strengths": ["Attempted to answer"],
            "missing_concepts": ["Needs more depth"],
            "learning_recommendations": ["Revise core concepts and practice explanation."],
        }

    def _fallback_question(
        self,
        session: InterviewSession,
        asked_questions: list[str],
        resume_anchors: list[str] | None = None,
        jd_focus: list[str] | None = None,
    ) -> str:
        anchors = resume_anchors or self._extract_resume_anchors(session.resume_text)
        focus_items = jd_focus or session.missing_keywords or session.matched_keywords or [session.domain]

        anchor_1 = anchors[0] if anchors else f"your {session.domain} experience"
        anchor_2 = anchors[1] if len(anchors) > 1 else anchor_1
        focus_1 = focus_items[0] if focus_items else session.domain
        focus_2 = focus_items[1] if len(focus_items) > 1 else focus_1

        question_bank = {
            "fundamental": [
                f"In your resume, you mentioned {anchor_1}; for this {session.domain} role where {focus_1} is important, how did you apply the fundamentals in that work?",
                f"You listed {anchor_2} on your resume—can you explain how that experience prepared you for {focus_1} expectations in this {session.domain} position?",
                f"From your resume example around {anchor_1}, what core {session.domain} concept did you rely on most, especially for {focus_2}?",
            ],
            "medium": [
                f"In your resume you mentioned {anchor_1}—walk me through one technical decision you made there that is relevant to {focus_1} in this {session.domain} role.",
                f"You highlighted {anchor_2} on your resume; how would you adapt that approach to meet this role’s requirement around {focus_1} in {session.domain}?",
                f"Looking at your work on {anchor_1}, how did you handle trade-offs, and what would you do differently to strengthen {focus_2} for this {session.domain} job?",
            ],
            "advanced": [
                f"In your resume project {anchor_1}, what architecture-level choice did you make, and how would you evolve it to better satisfy {focus_1} for this {session.domain} role?",
                f"You mentioned {anchor_2} in your resume—if this role needs stronger {focus_1}, what advanced changes would you implement and why?",
                f"Based on your resume experience with {anchor_1}, how would you optimize design, reliability, and scale for {focus_2} in a production {session.domain} environment?",
            ],
        }

        pool = question_bank.get(session.difficulty, question_bank["medium"])
        for question in pool:
            if question not in asked_questions:
                return question
        return (
            f"In your resume, you mentioned {anchor_1}; for this {session.domain} role with focus on {focus_1}, "
            "can you walk me through one challenging scenario and your technical approach?"
        )

    def _fallback_stage_question(
        self,
        session: InterviewSession,
        stage: str,
        asked_questions: list[str],
        resume_anchors: list[str] | None = None,
        jd_focus: list[str] | None = None,
    ) -> str:
        anchors = resume_anchors or self._extract_resume_anchors(session.resume_text)
        focus_items = jd_focus or session.missing_keywords or session.matched_keywords or [session.domain]

        anchor_1 = anchors[0] if anchors else f"your {session.domain} experience"
        anchor_2 = anchors[1] if len(anchors) > 1 else anchor_1
        focus_1 = focus_items[0] if focus_items else session.domain

        templates = {
            "resume_project_discussion": [
                f"From your resume, you mentioned {anchor_1}; can you walk me through your exact contribution and outcomes for that project in relation to {focus_1}?",
                f"You listed {anchor_2} on your resume—what was your ownership there, and how does it match this role’s expectations around {focus_1}?",
            ],
            "core_technical_questions": [
                f"In your resume work on {anchor_1}, which core {session.domain} concept was most critical, and why for {focus_1}?",
                f"Based on your {anchor_2} experience, how would you approach a core {session.domain} challenge relevant to {focus_1}?",
            ],
            "coding_problem_solving": [
                f"Using your experience from {anchor_1}, how would you break down and solve a coding problem where {focus_1} is the bottleneck?",
                f"In a coding task similar to your {anchor_2} project, what step-by-step method would you use to ensure correctness and performance for {focus_1}?",
            ],
            "system_architecture_discussion": [
                f"In your resume project {anchor_1}, what architecture choices did you make, and how would you improve them for this role’s {focus_1} needs?",
                f"Considering your {anchor_2} experience, how would you design a scalable {session.domain} architecture focused on {focus_1}?",
            ],
            "scenario_based_questions": [
                f"Suppose production issues appear in an area similar to your {anchor_1} project; how would you diagnose and resolve them while meeting {focus_1} goals?",
                f"Based on your work in {anchor_2}, how would you handle a high-pressure scenario where {focus_1} starts failing?",
            ],
        }

        candidates = templates.get(stage, [
            f"From your resume work on {anchor_1}, how would you approach a role-critical problem related to {focus_1}?"
        ])
        for question in candidates:
            if question not in asked_questions:
                return question

        return f"Using your experience in {anchor_1}, can you share your approach for handling {focus_1} in this {session.domain} role?"

    @staticmethod
    def _extract_resume_anchors(resume_text: str, limit: int = 8) -> list[str]:
        if not resume_text:
            return []

        lines = [line.strip(" -•\t") for line in resume_text.splitlines()]
        lines = [line for line in lines if len(line) >= 6]

        filtered: list[str] = []
        for line in lines:
            lowered = line.lower()
            if "@" in line or "linkedin" in lowered or "github" in lowered or "phone" in lowered:
                continue
            if any(token in lowered for token in ["project", "built", "developed", "implemented", "designed", "led", "engineer", "stack", "experience", "deployed"]):
                filtered.append(line[:120])

        anchors = filtered or [line[:120] for line in lines]

        unique: list[str] = []
        seen: set[str] = set()
        for item in anchors:
            normalized = re.sub(r"\s+", " ", item).strip().lower()
            if not normalized or normalized in seen:
                continue
            seen.add(normalized)
            unique.append(item.strip())
            if len(unique) >= limit:
                break
        return unique

    @staticmethod
    def _normalize_question(question: str) -> str:
        cleaned = question.strip().strip('"').strip("'")
        cleaned = re.sub(r"^\s*(question\s*[:\-]|q\s*[:\-]|\d+[\.)]\s*)", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if cleaned and not cleaned.endswith(("?", ".", "!")):
            cleaned = f"{cleaned}?"
        return cleaned

    @staticmethod
    def _fallback_dynamic_psychometric(last_answer: str, asked_questions: list[str], clarity_score: int) -> str:
        if clarity_score < 5:
            candidates = [
                "Could you explain one situation again with clear steps: context, action, and outcome?",
                "Can you give a concise example showing how you communicated a difficult idea to your team?",
            ]
        else:
            candidates = [
                "Tell me about a time you disagreed with a teammate. How did you resolve it?",
                "Describe a decision you made under pressure and how you evaluated trade-offs.",
                "Share an example of taking ownership beyond your formal role.",
                "Tell me about feedback you received and how it changed your approach.",
                "Describe a situation where priorities changed suddenly. How did you adapt?",
            ]

        lower = last_answer.lower()
        if "team" in lower or "collabor" in lower:
            candidates.insert(0, "Can you describe a conflict in a team and how you resolved it?")
        if "deadline" in lower or "pressure" in lower:
            candidates.insert(0, "What specific strategy do you use to prioritize tasks under pressure?")
        if "fail" in lower or "mistake" in lower:
            candidates.insert(0, "What did you change in your approach after that experience?")

        for question in candidates:
            if question not in asked_questions:
                return question
        return "Can you share another real example that highlights your decision-making and communication at work?"

    @staticmethod
    def _fallback_evaluation(answer: str) -> dict:
        word_count = len(answer.split())
        technical_score = 3 if word_count < 20 else 6 if word_count < 60 else 8
        clarity_score = 4 if word_count < 15 else 6 if word_count < 40 else 8
        return {
            "technical_score": technical_score,
            "clarity_score": clarity_score,
            "strengths": ["Provided a structured response"] if word_count >= 20 else ["Attempted response"],
            "missing_concepts": ["Add more technical depth"],
            "learning_recommendations": ["Use STAR format and include concrete technical details."],
        }
