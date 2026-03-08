"""
Auth module — DynamoDB + Redis cache + JWT + bcrypt
Mounted as /api/auth on the main FastAPI app.
Lookup order: Redis cache → DynamoDB. Writes go to both.
"""

import json
import logging
import os
import sys
import time
import datetime
import uuid
from decimal import Decimal
from pathlib import Path

import bcrypt
import boto3
import jwt
from botocore.exceptions import ClientError
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel

try:
    from app.redis_store import _get_redis, _mem_sessions
    from app.mssql_store import (
        get_last_mssql_error,
        get_user_coding_profile,
        get_user_coding_profile_by_email,
        insert_user_resume,
        list_user_resumes,
        upsert_user_coding_profiles,
    )
except ModuleNotFoundError:
    from redis_store import _get_redis, _mem_sessions
    from mssql_store import (
        get_last_mssql_error,
        get_user_coding_profile,
        get_user_coding_profile_by_email,
        insert_user_resume,
        list_user_resumes,
        upsert_user_coding_profiles,
    )

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["auth"])

# ── Config ──────────────────────────────────────────────────────────────────
JWT_SECRET = os.getenv("JWT_SECRET") or "change-me-in-production-please"
JWT_ALGORITHM = "HS256"
JWT_EXPIRY_HOURS = 72
TABLE_NAME = os.getenv("DYNAMO_AUTH_TABLE", "careertwin_users")
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")

bearer_scheme = HTTPBearer()
RESUME_UPLOAD_DIR = Path(__file__).resolve().parent.parent / "uploads" / "user_resumes"
RESUME_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Reuse careerpilot-ai coding insight logic from sibling project folder.
_CAREERPILOT_BACKEND_ROOT = Path(__file__).resolve().parents[3] / "careerpilot-ai"
if _CAREERPILOT_BACKEND_ROOT.exists():
    sys.path.insert(0, str(_CAREERPILOT_BACKEND_ROOT))
try:
    from backend.career_insights import (
        build_placement_insights,
        fetch_atcoder_insights,
        fetch_codechef_insights,
        fetch_codeforces_insights,
        fetch_github_insights,
        fetch_leetcode_insights,
    )
except Exception:
    build_placement_insights = None
    fetch_atcoder_insights = None
    fetch_codechef_insights = None
    fetch_codeforces_insights = None
    fetch_github_insights = None
    fetch_leetcode_insights = None

# ── DynamoDB resource ──────────────────────────────────────────────────────
try:
    _dynamo = boto3.resource("dynamodb", region_name=AWS_REGION)
    _table = _dynamo.Table(TABLE_NAME)
except Exception:
    _dynamo = None
    _table = None
    log.warning("DynamoDB unavailable — running with Redis/in-memory only")

# ── In-memory fallback stores ──────────────────────────────────────────────
_auth_sessions: dict[str, dict] = {}
_mem_users: dict[str, dict] = {}  # keyed by email

_CREDENTIAL_FIELDS = {
    "user_email",
    "name",
    "password_hash",
}


def _credential_record(user: dict) -> dict:
    """Keep only auth credentials for DynamoDB+Redis auth storage."""
    return {k: user.get(k) for k in _CREDENTIAL_FIELDS if k in user}

# ── User store helpers (Redis cache → DynamoDB → in-memory) ────────────────

def _cache_user(user: dict):
    """Write user record into Redis cache."""
    r = _get_redis()
    email = user.get("user_email") or user.get("email")
    if r and email:
        try:
            r.set(f"user:{email}", json.dumps(user))
        except Exception:
            log.warning("Redis cache write failed for %s", email)


def _save_user(user: dict):
    """Persist user to DynamoDB and cache in Redis."""
    credentials = _credential_record(user)
    email = credentials["user_email"]
    dynamo_ok = False
    # DynamoDB (primary)
    if _table:
        try:
            _table.put_item(
                Item=credentials,
                ConditionExpression="attribute_not_exists(user_email)",
            )
            dynamo_ok = True
        except ClientError as exc:
            code = exc.response["Error"]["Code"]
            if code == "ConditionalCheckFailedException":
                raise HTTPException(status_code=400, detail="Email already registered")
            # AccessDeniedException or other transient errors → fall back
            log.warning("DynamoDB put_item failed (%s) — falling back to local store", code)
        except Exception as exc:
            log.warning("DynamoDB put_item unexpected failure (%s) — falling back to local store", type(exc).__name__)
    # In-memory fallback (if DynamoDB unavailable or errored)
    if not dynamo_ok:
        if email in _mem_users:
            raise HTTPException(status_code=400, detail="Email already registered")
        _mem_users[email] = credentials
    # Redis cache
    _cache_user(credentials)


def _upsert_user(user: dict):
    """Upsert user to DynamoDB/in-memory and refresh Redis cache."""
    credentials = _credential_record(user)
    email = credentials["user_email"]
    wrote_primary = False

    if _table:
        try:
            _table.put_item(Item=credentials)
            wrote_primary = True
        except Exception as exc:
            log.warning("DynamoDB upsert failed (%s) — falling back to local store", type(exc).__name__)

    if not wrote_primary:
        _mem_users[email] = credentials

    _cache_user(credentials)


def _get_user(email: str) -> dict | None:
    """Redis cache → DynamoDB → in-memory."""
    def _hydrate_from_mssql(base: dict) -> dict:
        """Fill missing profile fields from MSSQL profile storage."""
        enriched = dict(base)

        # Pull profile fields (age, category, coding usernames, etc.)
        profile = get_user_coding_profile(str(base.get("id") or ""), email)
        if not profile:
            profile = get_user_coding_profile_by_email(email)
        if profile:
            for key in (
                "id",
                "name",
                "age",
                "gender",
                "contact_info",
                "category",
                "qualification",
                "academic_score",
                "study_year",
                "github_username",
                "leetcode_username",
                "atcoder_username",
                "codeforces_username",
                "codechef_username",
            ):
                current = enriched.get(key)
                if current in (None, "", 0):
                    profile_value = profile.get(key)
                    if profile_value not in (None, ""):
                        enriched[key] = profile_value

        if not enriched.get("user_email"):
            enriched["user_email"] = email
        return enriched

    # 1. Redis cache
    r = _get_redis()
    if r:
        data = None
        try:
            data = r.get(f"user:{email}")
        except Exception:
            log.warning("Redis cache read failed for %s", email)
        if data:
            try:
                item = json.loads(data)
                item = _hydrate_from_mssql(item)
                _cache_user(item)
                return item
            except json.JSONDecodeError:
                # Corrupt cache entry should not break authentication.
                try:
                    r.delete(f"user:{email}")
                except Exception:
                    pass
    # 2. DynamoDB
    if _table:
        try:
            resp = _table.get_item(Key={"user_email": email})
            item = resp.get("Item")
            if item:
                # Convert Decimal values from DynamoDB to JSON-safe primitives.
                def _convert(value):
                    if isinstance(value, Decimal):
                        return int(value) if value % 1 == 0 else float(value)
                    return value

                item = {k: _convert(v) for k, v in item.items()}
                item = _hydrate_from_mssql(item)
                _cache_user(item)  # warm cache
                return item
        except ClientError:
            log.warning("DynamoDB get_item failed for %s — skipping", email)
        except Exception:
            log.warning("DynamoDB unexpected read failure for %s — skipping", email)
    # 3. In-memory fallback
    mem_item = _mem_users.get(email)
    if mem_item:
        hydrated = _hydrate_from_mssql(mem_item)
        _mem_users[email] = hydrated
        _cache_user(hydrated)
        return hydrated

    # 4. MSSQL auth fallback
    return None


def _user_exists(email: str) -> bool:
    return _get_user(email) is not None

# ── Pydantic models ────────────────────────────────────────────────────────

class RegisterBody(BaseModel):
    name: str
    email: str
    password: str
    age: int
    gender: str
    contact_info: str
    category: str
    qualification: str
    academic_score: str
    study_year: str
    github_username: str
    leetcode_username: str
    atcoder_username: str
    codeforces_username: str
    codechef_username: str

class LoginBody(BaseModel):
    email: str
    password: str

class UserOut(BaseModel):
    id: str
    name: str
    email: str
    age: int | None = None
    gender: str = ""
    contact_info: str = ""
    category: str = ""
    qualification: str = ""
    academic_score: str = ""
    study_year: str = ""
    github_username: str = ""
    leetcode_username: str = ""
    atcoder_username: str = ""
    codeforces_username: str = ""
    codechef_username: str = ""

class AuthResponse(BaseModel):
    token: str
    user: UserOut


class UpdateProfileBody(BaseModel):
    name: str | None = None
    age: int | None = None
    gender: str | None = None
    contact_info: str | None = None
    category: str | None = None
    qualification: str | None = None
    academic_score: str | None = None
    study_year: str | None = None
    github_username: str | None = None
    leetcode_username: str | None = None
    atcoder_username: str | None = None
    codeforces_username: str | None = None
    codechef_username: str | None = None


class ResumeOut(BaseModel):
    id: int
    filename: str
    uploaded_at: str
    file_path: str


class CodingInsightsOut(BaseModel):
    github: dict | None = None
    leetcode: dict | None = None
    atcoder: dict | None = None
    codeforces: dict | None = None
    codechef: dict | None = None
    placement_insights: list[str] = []
    errors: list[str] = []

# ── JWT helpers ─────────────────────────────────────────────────────────────

def _create_token(user_id: str, email: str) -> str:
    session_id = uuid.uuid4().hex[:16]
    payload = {
        "sub": user_id,
        "email": email,
        "sid": session_id,
        "exp": datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=JWT_EXPIRY_HOURS),
    }
    token = jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)
    _store_auth_session(session_id, user_id)
    return token


def _store_auth_session(session_id: str, user_id: str):
    """Store an active auth session in Redis or in-memory."""
    r = _get_redis()
    key = f"auth_session:{session_id}"
    ttl = JWT_EXPIRY_HOURS * 3600
    if r:
        try:
            r.setex(key, ttl, user_id)
        except Exception:
            _auth_sessions[session_id] = {"user_id": user_id, "expires": time.time() + ttl}
    else:
        _auth_sessions[session_id] = {"user_id": user_id, "expires": time.time() + ttl}


def _invalidate_auth_session(session_id: str):
    """Remove an auth session (logout)."""
    r = _get_redis()
    key = f"auth_session:{session_id}"
    if r:
        try:
            r.delete(key)
        except Exception:
            pass
    else:
        _auth_sessions.pop(session_id, None)


def _is_session_valid(session_id: str) -> bool:
    """Check if an auth session is still valid."""
    r = _get_redis()
    key = f"auth_session:{session_id}"
    if r:
        try:
            return r.exists(key) > 0
        except Exception:
            entry = _auth_sessions.get(session_id)
            if not entry:
                return False
            if entry["expires"] < time.time():
                _auth_sessions.pop(session_id, None)
                return False
            return True
    else:
        entry = _auth_sessions.get(session_id)
        if not entry:
            return False
        if entry["expires"] < time.time():
            _auth_sessions.pop(session_id, None)
            return False
        return True


def _decode_token(token: str) -> str:
    try:
        data = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        session_id = data.get("sid")
        if session_id and not _is_session_valid(session_id):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired or logged out")
        return str(data["sub"])
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError) as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc))


def _decode_token_full(token: str) -> dict:
    """Decode token and return full payload (sub + sid)."""
    try:
        data = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return data
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError) as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc))


def _get_current_user_id(cred: HTTPAuthorizationCredentials = Depends(bearer_scheme)) -> str:
    return _decode_token(cred.credentials)

# ── Routes ──────────────────────────────────────────────────────────────────

@router.post("/register", response_model=AuthResponse)
def register(body: RegisterBody):
    base_profile = {
        "age": int(body.age),
        "gender": body.gender.strip(),
        "contact_info": body.contact_info.strip(),
        "category": body.category.strip(),
        "qualification": body.qualification.strip(),
        "academic_score": body.academic_score.strip(),
        "study_year": body.study_year.strip(),
    }
    profile_fields = {
        "github_username": body.github_username.strip(),
        "leetcode_username": body.leetcode_username.strip(),
        "atcoder_username": body.atcoder_username.strip(),
        "codeforces_username": body.codeforces_username.strip(),
        "codechef_username": body.codechef_username.strip(),
    }
    if base_profile["age"] <= 0:
        raise HTTPException(status_code=400, detail="Age must be a positive number")
    if base_profile["category"] not in {"Student", "Job Seeker"}:
        raise HTTPException(status_code=400, detail="Category must be Student or Job Seeker")
    required_base_values = [
        base_profile["gender"],
        base_profile["contact_info"],
        base_profile["qualification"],
        base_profile["academic_score"],
        base_profile["study_year"],
    ]
    if any(not value for value in required_base_values):
        raise HTTPException(status_code=400, detail="All profile and academic fields are required")
    if any(not value for value in profile_fields.values()):
        raise HTTPException(status_code=400, detail="All coding profile usernames are required")

    user_id = str(uuid.uuid4())
    hashed = bcrypt.hashpw(body.password.encode(), bcrypt.gensalt()).decode()
    user_record = {
        "user_email": body.email,
        "id": user_id,
        "name": body.name,
        "password_hash": hashed,
        "created_at": int(time.time()),
        **base_profile,
        **profile_fields,
    }
    _save_user(user_record)  # raises 400 if email already exists

    # Persist coding profile metadata in MSSQL (without auth password/hash).
    profile_written = upsert_user_coding_profiles(
        user_id=user_id,
        email=body.email,
        name=body.name,
        github_username=profile_fields["github_username"],
        leetcode_username=profile_fields["leetcode_username"],
        atcoder_username=profile_fields["atcoder_username"],
        codeforces_username=profile_fields["codeforces_username"],
        codechef_username=profile_fields["codechef_username"],
        age=base_profile["age"],
        gender=base_profile["gender"],
        contact_info=base_profile["contact_info"],
        category=base_profile["category"],
        qualification=base_profile["qualification"],
        academic_score=base_profile["academic_score"],
        study_year=base_profile["study_year"],
    )
    if not profile_written:
        raise HTTPException(status_code=503, detail=f"MSSQL write failed: {get_last_mssql_error() or 'unknown error'}")

    token = _create_token(user_id, body.email)
    return AuthResponse(
        token=token,
        user=UserOut(
            id=user_id,
            name=body.name,
            email=body.email,
            age=base_profile["age"],
            gender=base_profile["gender"],
            contact_info=base_profile["contact_info"],
            category=base_profile["category"],
            qualification=base_profile["qualification"],
            academic_score=base_profile["academic_score"],
            study_year=base_profile["study_year"],
            github_username=profile_fields["github_username"],
            leetcode_username=profile_fields["leetcode_username"],
            atcoder_username=profile_fields["atcoder_username"],
            codeforces_username=profile_fields["codeforces_username"],
            codechef_username=profile_fields["codechef_username"],
        ),
    )


@router.post("/login", response_model=AuthResponse)
def login(body: LoginBody):
    item = _get_user(body.email)
    if not item:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    # Backward compatibility with older user records.
    user_email = item.get("user_email") or item.get("email")
    password_hash = item.get("password_hash") or item.get("password")

    if not user_email or not password_hash:
        log.warning("Malformed user record for login email=%s", body.email)
        raise HTTPException(status_code=401, detail="Invalid email or password")

    try:
        is_valid = bcrypt.checkpw(body.password.encode(), str(password_hash).encode())
    except (ValueError, TypeError):
        log.warning("Invalid password hash for login email=%s", body.email)
        raise HTTPException(status_code=401, detail="Invalid email or password")

    if not is_valid:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    user_id = str(item.get("id") or "")
    if not user_id:
        # Dynamo now stores only email/name/password; resolve profile id from MSSQL.
        profile = get_user_coding_profile_by_email(str(user_email))
        if profile:
            user_id = str(profile.get("id") or "")
    user_name = str(item.get("name") or "User")
    if not user_id:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = _create_token(user_id, user_email)
    return AuthResponse(
        token=token,
        user=UserOut(
            id=user_id,
            name=user_name,
            email=user_email,
            age=int(item.get("age")) if item.get("age") is not None else None,
            gender=str(item.get("gender") or ""),
            contact_info=str(item.get("contact_info") or ""),
            category=str(item.get("category") or ""),
            qualification=str(item.get("qualification") or ""),
            academic_score=str(item.get("academic_score") or ""),
            study_year=str(item.get("study_year") or ""),
            github_username=str(item.get("github_username") or ""),
            leetcode_username=str(item.get("leetcode_username") or ""),
            atcoder_username=str(item.get("atcoder_username") or ""),
            codeforces_username=str(item.get("codeforces_username") or ""),
            codechef_username=str(item.get("codechef_username") or ""),
        ),
    )


@router.get("/me", response_model=UserOut)
def me(cred: HTTPAuthorizationCredentials = Depends(bearer_scheme)):
    _decode_token(cred.credentials)                  # validates session
    payload = _decode_token_full(cred.credentials)   # get full claims
    email = payload.get("email")
    if not email:
        raise HTTPException(status_code=401, detail="Token missing email claim")
    item = _get_user(email)
    if not item:
        # Fallback to MSSQL profile storage if cache/Dynamo data is unavailable.
        item = get_user_coding_profile_by_email(str(email))
        if item:
            _cache_user(item)
    if not item:
        raise HTTPException(status_code=404, detail="User not found")
    user_email = item.get("user_email") or item.get("email")
    user_id = item.get("id") or payload.get("sub")
    user_name = item.get("name")
    if not user_email or not user_id or not user_name:
        raise HTTPException(status_code=404, detail="User not found")
    return UserOut(
        id=str(user_id),
        name=str(user_name),
        email=str(user_email),
        age=int(item.get("age")) if item.get("age") is not None else None,
        gender=str(item.get("gender") or ""),
        contact_info=str(item.get("contact_info") or ""),
        category=str(item.get("category") or ""),
        qualification=str(item.get("qualification") or ""),
        academic_score=str(item.get("academic_score") or ""),
        study_year=str(item.get("study_year") or ""),
        github_username=str(item.get("github_username") or ""),
        leetcode_username=str(item.get("leetcode_username") or ""),
        atcoder_username=str(item.get("atcoder_username") or ""),
        codeforces_username=str(item.get("codeforces_username") or ""),
        codechef_username=str(item.get("codechef_username") or ""),
    )


@router.post("/logout")
def logout(cred: HTTPAuthorizationCredentials = Depends(bearer_scheme)):
    """Invalidate the current session so the token cannot be reused."""
    data = _decode_token_full(cred.credentials)
    session_id = data.get("sid")
    if session_id:
        _invalidate_auth_session(session_id)
    return {"message": "Logged out"}


@router.put("/profile", response_model=UserOut)
def update_profile(body: UpdateProfileBody, cred: HTTPAuthorizationCredentials = Depends(bearer_scheme)):
    _decode_token(cred.credentials)
    payload = _decode_token_full(cred.credentials)
    email = payload.get("email")
    if not email:
        raise HTTPException(status_code=401, detail="Token missing email claim")

    existing = _get_user(str(email))
    if not existing:
        existing = get_user_coding_profile_by_email(str(email))
    if not existing:
        raise HTTPException(status_code=404, detail="User not found")

    def _clean_optional(value: str | None, fallback: str = "") -> str:
        if value is None:
            return fallback
        return value.strip()

    name = _clean_optional(body.name, str(existing.get("name") or ""))
    if not name:
        raise HTTPException(status_code=400, detail="Name is required")

    raw_age = body.age if body.age is not None else existing.get("age")
    age_value: int | None = None
    if raw_age not in (None, ""):
        age_value = int(raw_age)
        if age_value <= 0:
            raise HTTPException(status_code=400, detail="Age must be a positive number")

    category = _clean_optional(body.category, str(existing.get("category") or "Student")) or "Student"
    if category not in {"Student", "Job Seeker"}:
        raise HTTPException(status_code=400, detail="Category must be Student or Job Seeker")

    user_id = str(existing.get("id") or payload.get("sub") or "")
    if not user_id:
        raise HTTPException(status_code=400, detail="Unable to resolve user id")

    updated_user = {
        **existing,
        "user_email": str(email),
        "id": user_id,
        "name": name,
        "age": age_value,
        "gender": _clean_optional(body.gender, str(existing.get("gender") or "")),
        "contact_info": _clean_optional(body.contact_info, str(existing.get("contact_info") or "")),
        "category": category,
        "qualification": _clean_optional(body.qualification, str(existing.get("qualification") or "")),
        "academic_score": _clean_optional(body.academic_score, str(existing.get("academic_score") or "")),
        "study_year": _clean_optional(body.study_year, str(existing.get("study_year") or "")),
        "github_username": _clean_optional(body.github_username, str(existing.get("github_username") or "")),
        "leetcode_username": _clean_optional(body.leetcode_username, str(existing.get("leetcode_username") or "")),
        "atcoder_username": _clean_optional(body.atcoder_username, str(existing.get("atcoder_username") or "")),
        "codeforces_username": _clean_optional(body.codeforces_username, str(existing.get("codeforces_username") or "")),
        "codechef_username": _clean_optional(body.codechef_username, str(existing.get("codechef_username") or "")),
    }
    _upsert_user(updated_user)

    profile_written = upsert_user_coding_profiles(
        user_id=user_id,
        email=str(email),
        name=updated_user["name"],
        github_username=updated_user["github_username"],
        leetcode_username=updated_user["leetcode_username"],
        atcoder_username=updated_user["atcoder_username"],
        codeforces_username=updated_user["codeforces_username"],
        codechef_username=updated_user["codechef_username"],
        age=updated_user["age"],
        gender=updated_user["gender"],
        contact_info=updated_user["contact_info"],
        category=updated_user["category"],
        qualification=updated_user["qualification"],
        academic_score=updated_user["academic_score"],
        study_year=updated_user["study_year"],
    )
    if not profile_written:
        raise HTTPException(status_code=503, detail=f"MSSQL write failed: {get_last_mssql_error() or 'unknown error'}")

    return UserOut(
        id=str(updated_user.get("id") or ""),
        name=updated_user["name"],
        email=str(email),
        age=int(updated_user["age"]) if updated_user.get("age") is not None else None,
        gender=updated_user["gender"],
        contact_info=updated_user["contact_info"],
        category=updated_user["category"],
        qualification=updated_user["qualification"],
        academic_score=updated_user["academic_score"],
        study_year=updated_user["study_year"],
        github_username=updated_user["github_username"],
        leetcode_username=updated_user["leetcode_username"],
        atcoder_username=updated_user["atcoder_username"],
        codeforces_username=updated_user["codeforces_username"],
        codechef_username=updated_user["codechef_username"],
    )


@router.post("/resumes", response_model=ResumeOut)
async def upload_resume(
    resume: UploadFile = File(...),
    cred: HTTPAuthorizationCredentials = Depends(bearer_scheme),
):
    _decode_token(cred.credentials)
    payload = _decode_token_full(cred.credentials)
    email = payload.get("email")
    user_id = payload.get("sub")
    if not email or not user_id:
        raise HTTPException(status_code=401, detail="Invalid authentication token")

    user = _get_user(str(email))
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    filename = (resume.filename or "").strip()
    if not filename:
        raise HTTPException(status_code=400, detail="Resume file name is required")
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF resumes are supported")

    safe_original = Path(filename).name
    user_dir = RESUME_UPLOAD_DIR / str(user_id)
    user_dir.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{uuid.uuid4().hex}_{safe_original}"
    stored_path = user_dir / stored_filename

    try:
        content = await resume.read()
        with open(stored_path, "wb") as destination:
            destination.write(content)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to save resume: {exc}") from exc

    inserted = insert_user_resume(
        user_id=str(user_id),
        original_filename=safe_original,
        stored_filename=stored_filename,
        file_path=str(stored_path),
    )
    if inserted is None:
        raise HTTPException(status_code=503, detail=f"Failed to store resume metadata: {get_last_mssql_error() or 'unknown error'}")

    return ResumeOut(
        id=int(inserted["id"]),
        filename=str(inserted["filename"]),
        uploaded_at=str(inserted["uploaded_at"]),
        file_path=str(inserted["file_path"]),
    )


@router.get("/resumes", response_model=list[ResumeOut])
def get_resumes(cred: HTTPAuthorizationCredentials = Depends(bearer_scheme)):
    _decode_token(cred.credentials)
    payload = _decode_token_full(cred.credentials)
    email = payload.get("email")
    user_id = payload.get("sub")
    if not email or not user_id:
        raise HTTPException(status_code=401, detail="Invalid authentication token")

    user = _get_user(str(email))
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    records = list_user_resumes(str(user_id))
    return [
        ResumeOut(
            id=int(item.get("id", 0)),
            filename=str(item.get("filename") or ""),
            uploaded_at=str(item.get("uploaded_at") or ""),
            file_path=str(item.get("file_path") or ""),
        )
        for item in records
    ]


@router.get("/coding-insights", response_model=CodingInsightsOut)
def get_coding_insights(cred: HTTPAuthorizationCredentials = Depends(bearer_scheme)):
    _decode_token(cred.credentials)
    payload = _decode_token_full(cred.credentials)
    email = payload.get("email")
    if not email:
        raise HTTPException(status_code=401, detail="Token missing email claim")

    user = _get_user(str(email))
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if build_placement_insights is None:
        raise HTTPException(status_code=503, detail="careerpilot-ai insights module is unavailable")

    github_data = None
    leetcode_data = None
    atcoder_data = None
    codeforces_data = None
    codechef_data = None
    errors: list[str] = []

    github_username = str(user.get("github_username") or "").strip()
    leetcode_username = str(user.get("leetcode_username") or "").strip()
    atcoder_username = str(user.get("atcoder_username") or "").strip()
    codeforces_username = str(user.get("codeforces_username") or "").strip()
    codechef_username = str(user.get("codechef_username") or "").strip()

    if github_username and fetch_github_insights is not None:
        try:
            github_data = fetch_github_insights(github_username)
        except Exception as exc:
            errors.append(f"GitHub: {exc}")

    if leetcode_username and fetch_leetcode_insights is not None:
        try:
            leetcode_data = fetch_leetcode_insights(leetcode_username)
        except Exception as exc:
            errors.append(f"LeetCode: {exc}")

    if atcoder_username and fetch_atcoder_insights is not None:
        try:
            atcoder_data = fetch_atcoder_insights(atcoder_username)
        except Exception as exc:
            errors.append(f"AtCoder: {exc}")

    if codeforces_username and fetch_codeforces_insights is not None:
        try:
            codeforces_data = fetch_codeforces_insights(codeforces_username)
        except Exception as exc:
            errors.append(f"Codeforces: {exc}")

    if codechef_username and fetch_codechef_insights is not None:
        try:
            codechef_data = fetch_codechef_insights(codechef_username)
        except Exception as exc:
            errors.append(f"CodeChef: {exc}")

    placement_insights = build_placement_insights(github_data, leetcode_data) if build_placement_insights else []

    return CodingInsightsOut(
        github=github_data,
        leetcode=leetcode_data,
        atcoder=atcoder_data,
        codeforces=codeforces_data,
        codechef=codechef_data,
        placement_insights=placement_insights,
        errors=errors,
    )
