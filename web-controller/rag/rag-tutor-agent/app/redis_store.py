"""
Redis-backed session & chat-history store.

Each session is keyed by a UUID and stored as a Redis hash:
  session:{id}  →  { state: JSON, messages: JSON, created_at, updated_at, title }

A sorted-set `sessions:index` keeps session IDs ordered by updated_at so we can
list recent sessions cheaply.

Falls back to an in-memory dict when Redis is unavailable (dev convenience).

Environment variable:
  REDIS_URL  –  defaults to redis://localhost:6379/0
"""

import json
import os
import time
import uuid

import redis

_REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
_pool: redis.ConnectionPool | None = None
_redis_available: bool | None = None  # lazy-checked on first call


def _get_redis() -> redis.Redis | None:
    """Return a Redis connection or None if Redis is unreachable."""
    global _pool, _redis_available
    if _redis_available is False:
        return None
    if _pool is None:
        _pool = redis.ConnectionPool.from_url(_REDIS_URL, decode_responses=True)
    r = redis.Redis(connection_pool=_pool)
    if _redis_available is None:
        try:
            r.ping()
            _redis_available = True
            print("[redis] Connected to Redis")
        except redis.ConnectionError:
            _redis_available = False
            print("[redis] Redis unavailable — using in-memory fallback")
            return None
    return r


# ── In-memory fallback ────────────────────────────────────────────────────────
_mem_sessions: dict[str, dict] = {}
_mem_index: list[tuple[float, str]] = []  # (updated_at, session_id)


# ── Session helpers ───────────────────────────────────────────────────────────

def _session_key(session_id: str) -> str:
    return f"session:{session_id}"


def create_session(state: dict, messages: list | None = None) -> str:
    """Create a new session and return its id."""
    r = _get_redis()
    session_id = uuid.uuid4().hex[:12]
    now = time.time()

    topics = state.get("topics", [])
    title = topics[0] if topics else "Untitled session"

    data = {
        "state": json.dumps(state, ensure_ascii=False),
        "messages": json.dumps(messages or [], ensure_ascii=False),
        "title": title,
        "created_at": str(now),
        "updated_at": str(now),
    }

    if r:
        r.hset(_session_key(session_id), mapping=data)
        r.zadd("sessions:index", {session_id: now})
    else:
        _mem_sessions[session_id] = data
        _mem_index.append((now, session_id))
    return session_id


def update_session(session_id: str, state: dict | None = None, messages: list | None = None):
    """Update state and/or messages of an existing session."""
    r = _get_redis()
    now = time.time()

    if r:
        key = _session_key(session_id)
        if not r.exists(key):
            return
        updates: dict[str, str] = {"updated_at": str(now)}
        if state is not None:
            updates["state"] = json.dumps(state, ensure_ascii=False)
            topics = state.get("topics", [])
            if topics:
                updates["title"] = topics[0]
        if messages is not None:
            updates["messages"] = json.dumps(messages, ensure_ascii=False)
        r.hset(key, mapping=updates)
        r.zadd("sessions:index", {session_id: now})
    else:
        if session_id not in _mem_sessions:
            return
        _mem_sessions[session_id]["updated_at"] = str(now)
        if state is not None:
            _mem_sessions[session_id]["state"] = json.dumps(state, ensure_ascii=False)
            topics = state.get("topics", [])
            if topics:
                _mem_sessions[session_id]["title"] = topics[0]
        if messages is not None:
            _mem_sessions[session_id]["messages"] = json.dumps(messages, ensure_ascii=False)
        # Update index
        _mem_index[:] = [(t, s) for t, s in _mem_index if s != session_id]
        _mem_index.append((now, session_id))


def get_session(session_id: str) -> dict | None:
    """Load a single session (state + messages)."""
    r = _get_redis()

    if r:
        raw = r.hgetall(_session_key(session_id))
    else:
        raw = _mem_sessions.get(session_id)

    if not raw:
        return None

    state = {}
    messages = []
    try:
        state = json.loads(raw.get("state", "{}"))
    except Exception:
        pass
    try:
        messages = json.loads(raw.get("messages", "[]"))
    except Exception:
        pass

    return {
        "id": session_id,
        "title": raw.get("title", "Untitled"),
        "state": state,
        "messages": messages,
        "created_at": float(raw.get("created_at", 0)),
        "updated_at": float(raw.get("updated_at", 0)),
    }


def list_sessions(limit: int = 50) -> list[dict]:
    """List recent sessions (newest first), returning id + title + timestamps."""
    r = _get_redis()

    if r:
        ids = r.zrevrange("sessions:index", 0, limit - 1)
    else:
        sorted_idx = sorted(_mem_index, key=lambda x: x[0], reverse=True)
        ids = [s for _, s in sorted_idx[:limit]]

    sessions = []
    for sid in ids:
        if r:
            raw = r.hgetall(_session_key(sid))
        else:
            raw = _mem_sessions.get(sid)
        if not raw:
            continue
        state = {}
        try:
            state = json.loads(raw.get("state", "{}"))
        except Exception:
            pass
        sessions.append({
            "id": sid,
            "title": raw.get("title", "Untitled"),
            "topics": state.get("topics", []),
            "current_index": state.get("current_index", -1),
            "created_at": float(raw.get("created_at", 0)),
            "updated_at": float(raw.get("updated_at", 0)),
        })
    return sessions


def delete_session(session_id: str):
    """Delete a session completely."""
    r = _get_redis()
    if r:
        r.delete(_session_key(session_id))
        r.zrem("sessions:index", session_id)
    else:
        _mem_sessions.pop(session_id, None)
        _mem_index[:] = [(t, s) for t, s in _mem_index if s != session_id]
