import json
import os
from datetime import datetime, timezone
from threading import Lock

from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(BASE_DIR, ".."))
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))
# Fallback to web-controller/.env for local development parity.
load_dotenv(os.path.abspath(os.path.join(PROJECT_ROOT, "..", "..", ".env")))

_SCHEMA_READY = False
_SCHEMA_LOCK = Lock()
_LAST_MSSQL_ERROR = ""


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_email(value: str) -> str:
    return (value or "").strip().lower()


def _load_pyodbc():
    try:
        import pyodbc  # type: ignore

        return pyodbc
    except Exception:
        return None


def _set_last_error(message: str) -> None:
    global _LAST_MSSQL_ERROR
    _LAST_MSSQL_ERROR = message


def get_last_mssql_error() -> str:
    return _LAST_MSSQL_ERROR


def _choose_odbc_driver() -> str:
    """Pick an installed SQL Server ODBC driver, with env override support."""
    env_driver = (os.getenv("MSSQL_ODBC_DRIVER") or "").strip()
    if env_driver:
        return env_driver

    pyodbc = _load_pyodbc()
    if pyodbc is None:
        return "ODBC Driver 18 for SQL Server"

    try:
        installed = set(pyodbc.drivers())
    except Exception:
        installed = set()

    for candidate in [
        "ODBC Driver 18 for SQL Server",
        "ODBC Driver 17 for SQL Server",
        "SQL Server",
    ]:
        if candidate in installed:
            return candidate

    return "ODBC Driver 18 for SQL Server"


def _jdbc_to_odbc(jdbc_url: str) -> str:
    raw = jdbc_url.strip()
    if raw.startswith("jdbc:sqlserver://"):
        raw = raw[len("jdbc:sqlserver://") :]

    # Split by ';' but preserve semicolons wrapped inside {...} values.
    segments: list[str] = []
    current: list[str] = []
    brace_depth = 0
    for ch in raw:
        if ch == "{":
            brace_depth += 1
        elif ch == "}" and brace_depth > 0:
            brace_depth -= 1

        if ch == ";" and brace_depth == 0:
            part = "".join(current).strip()
            if part:
                segments.append(part)
            current = []
            continue
        current.append(ch)

    tail = "".join(current).strip()
    if tail:
        segments.append(tail)

    if not segments:
        return ""

    host_port = segments[0]
    config: dict[str, str] = {}

    for segment in segments[1:]:
        if "=" not in segment:
            continue
        key, value = segment.split("=", 1)
        config[key.strip().lower()] = value.strip()

    host = host_port
    port = "1433"
    if ":" in host_port:
        host, port = host_port.split(":", 1)

    user = config.get("user", "") or config.get("username", "")
    password = config.get("password", "")
    database = config.get("database", "") or config.get("databasename", "")

    encrypt = config.get("encrypt", "true").lower() == "true"
    trust_cert = config.get("trustservercertificate", "false").lower() == "true"
    timeout = config.get("logintimeout", "30")

    if password.startswith("{") and password.endswith("}"):
        password = password[1:-1]

    odbc_parts = [
        f"DRIVER={{{_choose_odbc_driver()}}}",
        f"SERVER=tcp:{host},{port}",
        f"DATABASE={database}",
        f"UID={user}",
        f"PWD={password}",
        f"Encrypt={'yes' if encrypt else 'no'}",
        f"TrustServerCertificate={'yes' if trust_cert else 'no'}",
        f"Connection Timeout={timeout}",
    ]
    return ";".join(odbc_parts)


def _get_connection_string() -> str:
    direct = (os.getenv("MSSQL_CONNECTION_STRING") or "").strip()
    if direct:
        return direct

    jdbc = (os.getenv("MSSQL_JDBC_URL") or os.getenv("MSSQL_JDBC_CONNECTION") or "").strip()
    if jdbc:
        return _jdbc_to_odbc(jdbc)

    return ""


def _is_configured() -> bool:
    conn = _get_connection_string()
    if not conn:
        return False

    lowered = conn.lower()
    if "your_password_here" in lowered:
        return False

    return True


def _connect():
    pyodbc = _load_pyodbc()
    if pyodbc is None:
        return None

    conn_str = _get_connection_string()
    if not conn_str:
        return None

    try:
        _set_last_error("")
        return pyodbc.connect(conn_str)
    except Exception as exc:
        _set_last_error(f"connect failed: {exc}")
        return None


def _ensure_schema() -> bool:
    global _SCHEMA_READY
    if _SCHEMA_READY:
        return True

    with _SCHEMA_LOCK:
        if _SCHEMA_READY:
            return True

        if not _is_configured():
            _set_last_error("MSSQL is not configured")
            return False

        conn = _connect()
        if conn is None:
            return False

        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                IF OBJECT_ID('dbo.InterviewSessions', 'U') IS NULL
                BEGIN
                    CREATE TABLE dbo.InterviewSessions (
                        session_id NVARCHAR(64) NOT NULL PRIMARY KEY,
                        language NVARCHAR(20) NULL,
                        domain NVARCHAR(120) NULL,
                        ats_score INT NULL,
                        matched_keywords_json NVARCHAR(MAX) NULL,
                        missing_keywords_json NVARCHAR(MAX) NULL,
                        current_stage NVARCHAR(80) NULL,
                        difficulty NVARCHAR(40) NULL,
                        started_at_utc NVARCHAR(40) NULL,
                        updated_at_utc NVARCHAR(40) NULL,
                        resume_text NVARCHAR(MAX) NULL,
                        job_description NVARCHAR(MAX) NULL,
                        media_video_path NVARCHAR(1000) NULL,
                        media_audio_path NVARCHAR(1000) NULL
                    )
                END
                """
            )
            cursor.execute(
                """
                IF OBJECT_ID('dbo.InterviewTurns', 'U') IS NULL
                BEGIN
                    CREATE TABLE dbo.InterviewTurns (
                        id BIGINT IDENTITY(1,1) NOT NULL PRIMARY KEY,
                        session_id NVARCHAR(64) NOT NULL,
                        stage NVARCHAR(80) NULL,
                        question NVARCHAR(MAX) NULL,
                        answer NVARCHAR(MAX) NULL,
                        evaluation_json NVARCHAR(MAX) NULL,
                        sentiment_json NVARCHAR(MAX) NULL,
                        created_at_utc NVARCHAR(40) NULL
                    )
                END
                """
            )
            cursor.execute(
                """
                IF OBJECT_ID('dbo.InterviewFinalResults', 'U') IS NULL
                BEGIN
                    CREATE TABLE dbo.InterviewFinalResults (
                        session_id NVARCHAR(64) NOT NULL PRIMARY KEY,
                        interview_report_json NVARCHAR(MAX) NULL,
                        speaking_report_json NVARCHAR(MAX) NULL,
                        speaking_status NVARCHAR(40) NULL,
                        speaking_error NVARCHAR(MAX) NULL,
                        updated_at_utc NVARCHAR(40) NULL
                    )
                END
                """
            )
            cursor.execute(
                """
                IF OBJECT_ID('dbo.UserCodingProfiles', 'U') IS NULL
                BEGIN
                    CREATE TABLE dbo.UserCodingProfiles (
                        user_id NVARCHAR(64) NOT NULL PRIMARY KEY,
                        email NVARCHAR(320) NOT NULL,
                        name NVARCHAR(200) NULL,
                        github_username NVARCHAR(120) NULL,
                        leetcode_username NVARCHAR(120) NULL,
                        atcoder_username NVARCHAR(120) NULL,
                        codeforces_username NVARCHAR(120) NULL,
                        codechef_username NVARCHAR(120) NULL,
                        age INT NULL,
                        gender NVARCHAR(40) NULL,
                        contact_info NVARCHAR(200) NULL,
                        category NVARCHAR(40) NULL,
                        qualification NVARCHAR(200) NULL,
                        academic_score NVARCHAR(50) NULL,
                        study_year NVARCHAR(50) NULL,
                        created_at_utc NVARCHAR(40) NULL,
                        updated_at_utc NVARCHAR(40) NULL
                    )
                END
                """
            )
            cursor.execute(
                """
                IF OBJECT_ID('dbo.AuthUsers', 'U') IS NULL
                BEGIN
                    CREATE TABLE dbo.AuthUsers (
                        user_email NVARCHAR(320) NOT NULL PRIMARY KEY,
                        id NVARCHAR(64) NOT NULL,
                        name NVARCHAR(200) NULL,
                        password_hash NVARCHAR(255) NULL,
                        created_at BIGINT NULL,
                        age INT NULL,
                        gender NVARCHAR(40) NULL,
                        contact_info NVARCHAR(200) NULL,
                        category NVARCHAR(40) NULL,
                        qualification NVARCHAR(200) NULL,
                        academic_score NVARCHAR(50) NULL,
                        study_year NVARCHAR(50) NULL,
                        github_username NVARCHAR(120) NULL,
                        leetcode_username NVARCHAR(120) NULL,
                        atcoder_username NVARCHAR(120) NULL,
                        codeforces_username NVARCHAR(120) NULL,
                        codechef_username NVARCHAR(120) NULL,
                        updated_at_utc NVARCHAR(40) NULL
                    )
                END
                """
            )
            cursor.execute("IF COL_LENGTH('dbo.UserCodingProfiles', 'age') IS NULL ALTER TABLE dbo.UserCodingProfiles ADD age INT NULL")
            cursor.execute("IF COL_LENGTH('dbo.UserCodingProfiles', 'gender') IS NULL ALTER TABLE dbo.UserCodingProfiles ADD gender NVARCHAR(40) NULL")
            cursor.execute("IF COL_LENGTH('dbo.UserCodingProfiles', 'contact_info') IS NULL ALTER TABLE dbo.UserCodingProfiles ADD contact_info NVARCHAR(200) NULL")
            cursor.execute("IF COL_LENGTH('dbo.UserCodingProfiles', 'category') IS NULL ALTER TABLE dbo.UserCodingProfiles ADD category NVARCHAR(40) NULL")
            cursor.execute("IF COL_LENGTH('dbo.UserCodingProfiles', 'qualification') IS NULL ALTER TABLE dbo.UserCodingProfiles ADD qualification NVARCHAR(200) NULL")
            cursor.execute("IF COL_LENGTH('dbo.UserCodingProfiles', 'academic_score') IS NULL ALTER TABLE dbo.UserCodingProfiles ADD academic_score NVARCHAR(50) NULL")
            cursor.execute("IF COL_LENGTH('dbo.UserCodingProfiles', 'study_year') IS NULL ALTER TABLE dbo.UserCodingProfiles ADD study_year NVARCHAR(50) NULL")
            cursor.execute("IF COL_LENGTH('dbo.AuthUsers', 'age') IS NULL ALTER TABLE dbo.AuthUsers ADD age INT NULL")
            cursor.execute("IF COL_LENGTH('dbo.AuthUsers', 'gender') IS NULL ALTER TABLE dbo.AuthUsers ADD gender NVARCHAR(40) NULL")
            cursor.execute("IF COL_LENGTH('dbo.AuthUsers', 'contact_info') IS NULL ALTER TABLE dbo.AuthUsers ADD contact_info NVARCHAR(200) NULL")
            cursor.execute("IF COL_LENGTH('dbo.AuthUsers', 'category') IS NULL ALTER TABLE dbo.AuthUsers ADD category NVARCHAR(40) NULL")
            cursor.execute("IF COL_LENGTH('dbo.AuthUsers', 'qualification') IS NULL ALTER TABLE dbo.AuthUsers ADD qualification NVARCHAR(200) NULL")
            cursor.execute("IF COL_LENGTH('dbo.AuthUsers', 'academic_score') IS NULL ALTER TABLE dbo.AuthUsers ADD academic_score NVARCHAR(50) NULL")
            cursor.execute("IF COL_LENGTH('dbo.AuthUsers', 'study_year') IS NULL ALTER TABLE dbo.AuthUsers ADD study_year NVARCHAR(50) NULL")
            cursor.execute("IF COL_LENGTH('dbo.AuthUsers', 'github_username') IS NULL ALTER TABLE dbo.AuthUsers ADD github_username NVARCHAR(120) NULL")
            cursor.execute("IF COL_LENGTH('dbo.AuthUsers', 'leetcode_username') IS NULL ALTER TABLE dbo.AuthUsers ADD leetcode_username NVARCHAR(120) NULL")
            cursor.execute("IF COL_LENGTH('dbo.AuthUsers', 'atcoder_username') IS NULL ALTER TABLE dbo.AuthUsers ADD atcoder_username NVARCHAR(120) NULL")
            cursor.execute("IF COL_LENGTH('dbo.AuthUsers', 'codeforces_username') IS NULL ALTER TABLE dbo.AuthUsers ADD codeforces_username NVARCHAR(120) NULL")
            cursor.execute("IF COL_LENGTH('dbo.AuthUsers', 'codechef_username') IS NULL ALTER TABLE dbo.AuthUsers ADD codechef_username NVARCHAR(120) NULL")
            cursor.execute("IF COL_LENGTH('dbo.AuthUsers', 'updated_at_utc') IS NULL ALTER TABLE dbo.AuthUsers ADD updated_at_utc NVARCHAR(40) NULL")
            cursor.execute(
                """
                IF OBJECT_ID('dbo.UserResumes', 'U') IS NULL
                BEGIN
                    CREATE TABLE dbo.UserResumes (
                        id BIGINT IDENTITY(1,1) NOT NULL PRIMARY KEY,
                        user_id NVARCHAR(64) NOT NULL,
                        original_filename NVARCHAR(260) NOT NULL,
                        stored_filename NVARCHAR(260) NOT NULL,
                        file_path NVARCHAR(1000) NOT NULL,
                        uploaded_at_utc NVARCHAR(40) NULL
                    )
                END
                """
            )
            conn.commit()
            _SCHEMA_READY = True
            return True
        except Exception:
            _set_last_error("schema initialization failed")
            return False
        finally:
            try:
                conn.close()
            except Exception:
                pass


def upsert_interview_session(session) -> bool:
    if not _ensure_schema():
        return False

    conn = _connect()
    if conn is None:
        return False

    try:
        cursor = conn.cursor()
        now = _utcnow_iso()
        cursor.execute(
            """
            IF EXISTS (SELECT 1 FROM dbo.InterviewSessions WHERE session_id = ?)
            BEGIN
                UPDATE dbo.InterviewSessions
                SET
                    language = ?,
                    domain = ?,
                    ats_score = ?,
                    matched_keywords_json = ?,
                    missing_keywords_json = ?,
                    current_stage = ?,
                    difficulty = ?,
                    started_at_utc = ?,
                    updated_at_utc = ?,
                    resume_text = ?,
                    job_description = ?
                WHERE session_id = ?
            END
            ELSE
            BEGIN
                INSERT INTO dbo.InterviewSessions (
                    session_id,
                    language,
                    domain,
                    ats_score,
                    matched_keywords_json,
                    missing_keywords_json,
                    current_stage,
                    difficulty,
                    started_at_utc,
                    updated_at_utc,
                    resume_text,
                    job_description
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            END
            """,
            session.session_id,
            session.language,
            session.domain,
            int(getattr(session, "ats_score", 0) or 0),
            json.dumps(getattr(session, "matched_keywords", []) or [], ensure_ascii=False),
            json.dumps(getattr(session, "missing_keywords", []) or [], ensure_ascii=False),
            getattr(session, "current_stage", ""),
            getattr(session, "difficulty", "medium"),
            str(getattr(session, "started_at", "")),
            now,
            getattr(session, "resume_text", ""),
            getattr(session, "job_description", ""),
            session.session_id,
            session.session_id,
            session.language,
            session.domain,
            int(getattr(session, "ats_score", 0) or 0),
            json.dumps(getattr(session, "matched_keywords", []) or [], ensure_ascii=False),
            json.dumps(getattr(session, "missing_keywords", []) or [], ensure_ascii=False),
            getattr(session, "current_stage", ""),
            getattr(session, "difficulty", "medium"),
            str(getattr(session, "started_at", "")),
            now,
            getattr(session, "resume_text", ""),
            getattr(session, "job_description", ""),
        )
        conn.commit()
        return True
    except Exception:
        return False
    finally:
        try:
            conn.close()
        except Exception:
            pass


def insert_interview_turn(
    session_id: str,
    stage: str,
    question: str,
    answer: str,
    evaluation: dict,
    sentiment: dict,
) -> bool:
    if not _ensure_schema():
        return False

    conn = _connect()
    if conn is None:
        return False

    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO dbo.InterviewTurns (
                session_id,
                stage,
                question,
                answer,
                evaluation_json,
                sentiment_json,
                created_at_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            session_id,
            stage,
            question,
            answer,
            json.dumps(evaluation or {}, ensure_ascii=False),
            json.dumps(sentiment or {}, ensure_ascii=False),
            _utcnow_iso(),
        )
        conn.commit()
        return True
    except Exception:
        return False
    finally:
        try:
            conn.close()
        except Exception:
            pass


def update_session_media_paths(session_id: str, video_path: str, audio_path: str) -> bool:
    if not _ensure_schema():
        return False

    conn = _connect()
    if conn is None:
        return False

    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE dbo.InterviewSessions
            SET media_video_path = ?,
                media_audio_path = ?,
                updated_at_utc = ?
            WHERE session_id = ?
            """,
            video_path,
            audio_path,
            _utcnow_iso(),
            session_id,
        )
        conn.commit()
        return True
    except Exception:
        return False
    finally:
        try:
            conn.close()
        except Exception:
            pass


def upsert_final_results(
    session_id: str,
    interview_report: dict,
    speaking_report: dict | None,
    speaking_status: str,
    speaking_error: str | None = None,
) -> bool:
    if not _ensure_schema():
        return False

    conn = _connect()
    if conn is None:
        return False

    try:
        cursor = conn.cursor()
        now = _utcnow_iso()
        cursor.execute(
            """
            IF EXISTS (SELECT 1 FROM dbo.InterviewFinalResults WHERE session_id = ?)
            BEGIN
                UPDATE dbo.InterviewFinalResults
                SET interview_report_json = ?,
                    speaking_report_json = ?,
                    speaking_status = ?,
                    speaking_error = ?,
                    updated_at_utc = ?
                WHERE session_id = ?
            END
            ELSE
            BEGIN
                INSERT INTO dbo.InterviewFinalResults (
                    session_id,
                    interview_report_json,
                    speaking_report_json,
                    speaking_status,
                    speaking_error,
                    updated_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?)
            END
            """,
            session_id,
            json.dumps(interview_report or {}, ensure_ascii=False),
            json.dumps(speaking_report, ensure_ascii=False) if speaking_report is not None else None,
            speaking_status,
            speaking_error,
            now,
            session_id,
            session_id,
            json.dumps(interview_report or {}, ensure_ascii=False),
            json.dumps(speaking_report, ensure_ascii=False) if speaking_report is not None else None,
            speaking_status,
            speaking_error,
            now,
        )
        conn.commit()
        return True
    except Exception:
        return False
    finally:
        try:
            conn.close()
        except Exception:
            pass


def upsert_user_coding_profiles(
    user_id: str,
    email: str,
    name: str,
    github_username: str,
    leetcode_username: str,
    atcoder_username: str,
    codeforces_username: str,
    codechef_username: str,
    age: int | None,
    gender: str,
    contact_info: str,
    category: str,
    qualification: str,
    academic_score: str,
    study_year: str,
) -> bool:
    if not _ensure_schema():
        return False

    conn = _connect()
    if conn is None:
        return False

    try:
        cursor = conn.cursor()
        now = _utcnow_iso()
        normalized_email = _normalize_email(email)
        cursor.execute(
            """
            IF EXISTS (SELECT 1 FROM dbo.UserCodingProfiles WHERE user_id = ?)
            BEGIN
                UPDATE dbo.UserCodingProfiles
                SET email = ?,
                    name = ?,
                    github_username = ?,
                    leetcode_username = ?,
                    atcoder_username = ?,
                    codeforces_username = ?,
                    codechef_username = ?,
                    age = ?,
                    gender = ?,
                    contact_info = ?,
                    category = ?,
                    qualification = ?,
                    academic_score = ?,
                    study_year = ?,
                    updated_at_utc = ?
                WHERE user_id = ?
            END
            ELSE
            BEGIN
                INSERT INTO dbo.UserCodingProfiles (
                    user_id,
                    email,
                    name,
                    github_username,
                    leetcode_username,
                    atcoder_username,
                    codeforces_username,
                    codechef_username,
                    age,
                    gender,
                    contact_info,
                    category,
                    qualification,
                    academic_score,
                    study_year,
                    created_at_utc,
                    updated_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            END
            """,
            user_id,
            normalized_email,
            name,
            github_username,
            leetcode_username,
            atcoder_username,
            codeforces_username,
            codechef_username,
            age,
            gender,
            contact_info,
            category,
            qualification,
            academic_score,
            study_year,
            now,
            user_id,
            user_id,
            normalized_email,
            name,
            github_username,
            leetcode_username,
            atcoder_username,
            codeforces_username,
            codechef_username,
            age,
            gender,
            contact_info,
            category,
            qualification,
            academic_score,
            study_year,
            now,
            now,
        )
        conn.commit()
        return True
    except Exception:
        return False
    finally:
        try:
            conn.close()
        except Exception:
            pass


def insert_user_resume(
    user_id: str,
    original_filename: str,
    stored_filename: str,
    file_path: str,
) -> dict | None:
    if not _ensure_schema():
        return None

    conn = _connect()
    if conn is None:
        return None

    try:
        cursor = conn.cursor()
        uploaded_at = _utcnow_iso()
        cursor.execute(
            """
            INSERT INTO dbo.UserResumes (
                user_id,
                original_filename,
                stored_filename,
                file_path,
                uploaded_at_utc
            ) VALUES (?, ?, ?, ?, ?)
            """,
            user_id,
            original_filename,
            stored_filename,
            file_path,
            uploaded_at,
        )
        cursor.execute("SELECT CAST(SCOPE_IDENTITY() AS BIGINT)")
        resume_id_row = cursor.fetchone()
        conn.commit()
        resume_id = int(resume_id_row[0]) if resume_id_row else 0
        return {
            "id": resume_id,
            "user_id": user_id,
            "filename": original_filename,
            "stored_filename": stored_filename,
            "file_path": file_path,
            "uploaded_at": uploaded_at,
        }
    except Exception:
        return None
    finally:
        try:
            conn.close()
        except Exception:
            pass


def list_user_resumes(user_id: str) -> list[dict]:
    if not _ensure_schema():
        return []

    conn = _connect()
    if conn is None:
        return []

    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, original_filename, stored_filename, file_path, uploaded_at_utc
            FROM dbo.UserResumes
            WHERE user_id = ?
            ORDER BY id DESC
            """,
            user_id,
        )
        rows = cursor.fetchall()
        results: list[dict] = []
        for row in rows:
            results.append(
                {
                    "id": int(row[0]),
                    "filename": str(row[1] or ""),
                    "stored_filename": str(row[2] or ""),
                    "file_path": str(row[3] or ""),
                    "uploaded_at": str(row[4] or ""),
                }
            )
        return results
    except Exception:
        return []
    finally:
        try:
            conn.close()
        except Exception:
            pass


def get_user_coding_profile_by_email(email: str) -> dict | None:
    """Fetch profile details from MSSQL by email for fallback profile hydration."""
    if not _ensure_schema():
        return None

    conn = _connect()
    if conn is None:
        return None

    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT user_id, email, name,
                   github_username, leetcode_username, atcoder_username,
                   codeforces_username, codechef_username,
                   age, gender, contact_info, category,
                   qualification, academic_score, study_year
            FROM dbo.UserCodingProfiles
            WHERE LOWER(LTRIM(RTRIM(email))) = LOWER(LTRIM(RTRIM(?)))
            """,
            _normalize_email(email),
        )
        row = cursor.fetchone()
        if not row:
            return None

        return {
            "id": str(row[0] or ""),
            "user_email": str(row[1] or email),
            "name": str(row[2] or "User"),
            "github_username": str(row[3] or ""),
            "leetcode_username": str(row[4] or ""),
            "atcoder_username": str(row[5] or ""),
            "codeforces_username": str(row[6] or ""),
            "codechef_username": str(row[7] or ""),
            "age": int(row[8]) if row[8] is not None else None,
            "gender": str(row[9] or ""),
            "contact_info": str(row[10] or ""),
            "category": str(row[11] or ""),
            "qualification": str(row[12] or ""),
            "academic_score": str(row[13] or ""),
            "study_year": str(row[14] or ""),
        }
    except Exception:
        return None
    finally:
        try:
            conn.close()
        except Exception:
            pass


def get_user_coding_profile(user_id: str | None, email: str | None) -> dict | None:
    """Fetch profile by user_id first, then by normalized email fallback."""
    if not _ensure_schema():
        return None

    conn = _connect()
    if conn is None:
        return None

    try:
        cursor = conn.cursor()

        row = None
        if user_id:
            cursor.execute(
                """
                SELECT user_id, email, name,
                       github_username, leetcode_username, atcoder_username,
                       codeforces_username, codechef_username,
                       age, gender, contact_info, category,
                       qualification, academic_score, study_year
                FROM dbo.UserCodingProfiles
                WHERE user_id = ?
                """,
                str(user_id),
            )
            row = cursor.fetchone()

        if row is None and email:
            cursor.execute(
                """
                SELECT user_id, email, name,
                       github_username, leetcode_username, atcoder_username,
                       codeforces_username, codechef_username,
                       age, gender, contact_info, category,
                       qualification, academic_score, study_year
                FROM dbo.UserCodingProfiles
                WHERE LOWER(LTRIM(RTRIM(email))) = LOWER(LTRIM(RTRIM(?)))
                """,
                _normalize_email(email),
            )
            row = cursor.fetchone()

        if not row:
            return None

        return {
            "id": str(row[0] or ""),
            "user_email": str(row[1] or (email or "")),
            "name": str(row[2] or "User"),
            "github_username": str(row[3] or ""),
            "leetcode_username": str(row[4] or ""),
            "atcoder_username": str(row[5] or ""),
            "codeforces_username": str(row[6] or ""),
            "codechef_username": str(row[7] or ""),
            "age": int(row[8]) if row[8] is not None else None,
            "gender": str(row[9] or ""),
            "contact_info": str(row[10] or ""),
            "category": str(row[11] or ""),
            "qualification": str(row[12] or ""),
            "academic_score": str(row[13] or ""),
            "study_year": str(row[14] or ""),
        }
    except Exception:
        return None
    finally:
        try:
            conn.close()
        except Exception:
            pass


def upsert_auth_user(user: dict) -> bool:
    """Persist full auth user record in MSSQL so login works without Dynamo."""
    if not _ensure_schema():
        return False

    conn = _connect()
    if conn is None:
        return False

    try:
        cursor = conn.cursor()
        now = _utcnow_iso()
        cursor.execute(
            """
            IF EXISTS (SELECT 1 FROM dbo.AuthUsers WHERE user_email = ?)
            BEGIN
                UPDATE dbo.AuthUsers
                SET id = ?,
                    name = ?,
                    password_hash = ?,
                    created_at = ?,
                    age = ?,
                    gender = ?,
                    contact_info = ?,
                    category = ?,
                    qualification = ?,
                    academic_score = ?,
                    study_year = ?,
                    github_username = ?,
                    leetcode_username = ?,
                    atcoder_username = ?,
                    codeforces_username = ?,
                    codechef_username = ?,
                    updated_at_utc = ?
                WHERE user_email = ?
            END
            ELSE
            BEGIN
                INSERT INTO dbo.AuthUsers (
                    user_email, id, name, password_hash, created_at,
                    age, gender, contact_info, category, qualification,
                    academic_score, study_year,
                    github_username, leetcode_username, atcoder_username,
                    codeforces_username, codechef_username, updated_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            END
            """,
            str(user.get("user_email") or user.get("email") or ""),
            str(user.get("id") or ""),
            str(user.get("name") or ""),
            str(user.get("password_hash") or ""),
            int(user.get("created_at") or 0),
            int(user.get("age")) if user.get("age") is not None else None,
            str(user.get("gender") or ""),
            str(user.get("contact_info") or ""),
            str(user.get("category") or ""),
            str(user.get("qualification") or ""),
            str(user.get("academic_score") or ""),
            str(user.get("study_year") or ""),
            str(user.get("github_username") or ""),
            str(user.get("leetcode_username") or ""),
            str(user.get("atcoder_username") or ""),
            str(user.get("codeforces_username") or ""),
            str(user.get("codechef_username") or ""),
            now,
            str(user.get("user_email") or user.get("email") or ""),
            str(user.get("user_email") or user.get("email") or ""),
            str(user.get("id") or ""),
            str(user.get("name") or ""),
            str(user.get("password_hash") or ""),
            int(user.get("created_at") or 0),
            int(user.get("age")) if user.get("age") is not None else None,
            str(user.get("gender") or ""),
            str(user.get("contact_info") or ""),
            str(user.get("category") or ""),
            str(user.get("qualification") or ""),
            str(user.get("academic_score") or ""),
            str(user.get("study_year") or ""),
            str(user.get("github_username") or ""),
            str(user.get("leetcode_username") or ""),
            str(user.get("atcoder_username") or ""),
            str(user.get("codeforces_username") or ""),
            str(user.get("codechef_username") or ""),
            now,
        )
        conn.commit()
        return True
    except Exception as exc:
        _set_last_error(f"upsert_auth_user failed: {exc}")
        return False
    finally:
        try:
            conn.close()
        except Exception:
            pass


def get_auth_user_by_email(email: str) -> dict | None:
    """Read full auth user record from MSSQL by email."""
    if not _ensure_schema():
        return None

    conn = _connect()
    if conn is None:
        return None

    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT user_email, id, name, password_hash, created_at,
                   age, gender, contact_info, category, qualification,
                   academic_score, study_year,
                   github_username, leetcode_username, atcoder_username,
                   codeforces_username, codechef_username
            FROM dbo.AuthUsers
            WHERE user_email = ?
            """,
            email,
        )
        row = cursor.fetchone()
        if not row:
            return None
        return {
            "user_email": str(row[0] or email),
            "id": str(row[1] or ""),
            "name": str(row[2] or "User"),
            "password_hash": str(row[3] or ""),
            "created_at": int(row[4]) if row[4] is not None else 0,
            "age": int(row[5]) if row[5] is not None else None,
            "gender": str(row[6] or ""),
            "contact_info": str(row[7] or ""),
            "category": str(row[8] or ""),
            "qualification": str(row[9] or ""),
            "academic_score": str(row[10] or ""),
            "study_year": str(row[11] or ""),
            "github_username": str(row[12] or ""),
            "leetcode_username": str(row[13] or ""),
            "atcoder_username": str(row[14] or ""),
            "codeforces_username": str(row[15] or ""),
            "codechef_username": str(row[16] or ""),
        }
    except Exception as exc:
        _set_last_error(f"get_auth_user_by_email failed: {exc}")
        return None
    finally:
        try:
            conn.close()
        except Exception:
            pass
