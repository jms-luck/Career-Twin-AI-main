from __future__ import annotations

from datetime import date, timedelta
from typing import List

from pymongo import ASCENDING, MongoClient
from pymongo.collection import Collection
from pymongo.errors import PyMongoError
from bson import ObjectId
from bson.errors import InvalidId

from .config import settings

_client: MongoClient | None = None
_collection: Collection | None = None
_todo_collection: Collection | None = None
_roadmap_collection: Collection | None = None


def _get_collection() -> Collection:
    global _client, _collection, _todo_collection, _roadmap_collection
    if _collection is not None:
        return _collection

    mongodb_uri = settings.mongodb_uri
    mongodb_db = settings.mongodb_db

    try:
        _client = MongoClient(mongodb_uri, serverSelectionTimeoutMS=15000)
        _client.admin.command("ping")
        _collection = _client[mongodb_db]["user_progress"]
        _collection.create_index([("user_id", ASCENDING), ("date", ASCENDING)])
        _todo_collection = _client[mongodb_db]["user_todos"]
        _todo_collection.create_index([("user_id", ASCENDING), ("date", ASCENDING)])
        _roadmap_collection = _client[mongodb_db]["user_roadmaps"]
        _roadmap_collection.create_index([("user_id", ASCENDING), ("created_at", ASCENDING)])
    except PyMongoError as exc:
        raise RuntimeError(f"MongoDB connection failed: {exc}") from exc

    return _collection


def add_progress(record: dict) -> None:
    collection = _get_collection()
    doc = dict(record)
    if hasattr(doc.get("date"), "isoformat"):
        doc["date"] = doc["date"].isoformat()

    try:
        collection.insert_one(doc)
    except PyMongoError as exc:
        raise RuntimeError(f"Failed to insert progress record: {exc}") from exc


def get_user_progress(user_id: str) -> List[dict]:
    collection = _get_collection()
    try:
        cursor = collection.find({"user_id": user_id}, {"_id": 0})
        return list(cursor)
    except PyMongoError as exc:
        raise RuntimeError(f"Failed to read progress records: {exc}") from exc


def _get_todo_collection() -> Collection:
    _get_collection()
    if _todo_collection is None:
        raise RuntimeError("MongoDB todo collection not initialized")
    return _todo_collection


def _get_roadmap_collection() -> Collection:
    _get_collection()
    if _roadmap_collection is None:
        raise RuntimeError("MongoDB roadmap collection not initialized")
    return _roadmap_collection


def list_todos(user_id: str, todo_date: date) -> List[dict]:
    collection = _get_todo_collection()
    date_value = todo_date.isoformat() if hasattr(todo_date, "isoformat") else str(todo_date)
    try:
        cursor = collection.find(
            {"user_id": user_id, "date": date_value},
            {"text": 1, "done": 1},
        )
        return [
            {"id": str(doc["_id"]), "text": doc.get("text", ""), "done": bool(doc.get("done", False))}
            for doc in cursor
        ]
    except PyMongoError as exc:
        raise RuntimeError(f"Failed to list todos: {exc}") from exc


def create_todo(user_id: str, todo_date: date, text: str) -> dict:
    collection = _get_todo_collection()
    date_value = todo_date.isoformat() if hasattr(todo_date, "isoformat") else str(todo_date)
    doc = {"user_id": user_id, "date": date_value, "text": text.strip(), "done": False}
    try:
        result = collection.insert_one(doc)
        return {"id": str(result.inserted_id), "text": doc["text"], "done": False}
    except PyMongoError as exc:
        raise RuntimeError(f"Failed to create todo: {exc}") from exc


def update_todo(user_id: str, todo_id: str, done: bool) -> None:
    collection = _get_todo_collection()
    try:
        object_id = ObjectId(todo_id)
    except InvalidId as exc:
        raise RuntimeError(f"Invalid todo id: {todo_id}") from exc

    try:
        result = collection.update_one(
            {"_id": object_id, "user_id": user_id},
            {"$set": {"done": bool(done)}},
        )
        if result.matched_count == 0:
            raise RuntimeError("Todo not found")
    except PyMongoError as exc:
        raise RuntimeError(f"Failed to update todo: {exc}") from exc


def delete_todo(user_id: str, todo_id: str) -> None:
    collection = _get_todo_collection()
    try:
        object_id = ObjectId(todo_id)
    except InvalidId as exc:
        raise RuntimeError(f"Invalid todo id: {todo_id}") from exc

    try:
        result = collection.delete_one({"_id": object_id, "user_id": user_id})
        if result.deleted_count == 0:
            raise RuntimeError("Todo not found")
    except PyMongoError as exc:
        raise RuntimeError(f"Failed to delete todo: {exc}") from exc


def clear_todos_for_date(user_id: str, todo_date: date) -> None:
    collection = _get_todo_collection()
    date_value = todo_date.isoformat() if hasattr(todo_date, "isoformat") else str(todo_date)
    try:
        collection.delete_many({"user_id": user_id, "date": date_value})
    except PyMongoError as exc:
        raise RuntimeError(f"Failed to clear todos: {exc}") from exc


def save_generated_roadmap(user_id: str, company: str, role: str, weeks: int, roadmap: List[dict]) -> None:
    collection = _get_roadmap_collection()
    doc = {
        "user_id": user_id,
        "company": company,
        "role": role,
        "weeks": int(weeks),
        "roadmap": roadmap,
        "created_at": date.today().isoformat(),
    }
    try:
        collection.insert_one(doc)
    except PyMongoError as exc:
        raise RuntimeError(f"Failed to save roadmap: {exc}") from exc


def create_todos_from_roadmap(user_id: str, roadmap: List[dict], start_date: date | None = None) -> int:
    collection = _get_todo_collection()
    base = start_date or date.today()
    created = 0

    try:
        for week in roadmap:
            week_no = int(week.get("week", 1) or 1)
            day_anchor = base + timedelta(days=max(0, week_no - 1) * 7)
            tasks = week.get("daily_tasks", []) or []
            for idx, task in enumerate(tasks[:4]):
                todo_date = (day_anchor + timedelta(days=idx)).isoformat()
                text = f"[Roadmap W{week_no}] {str(task).strip()}"

                exists = collection.find_one(
                    {"user_id": user_id, "date": todo_date, "text": text},
                    {"_id": 1},
                )
                if exists:
                    continue

                collection.insert_one(
                    {
                        "user_id": user_id,
                        "date": todo_date,
                        "text": text,
                        "done": False,
                    }
                )
                created += 1
    except PyMongoError as exc:
        raise RuntimeError(f"Failed to create roadmap todos: {exc}") from exc

    return created
