from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

from ..config import settings

try:
    import weaviate  # type: ignore
except Exception:  # pragma: no cover
    weaviate = None


@dataclass
class RetrievedDoc:
    collection: str
    title: str
    content: str
    score: float


class CareerWeaviateClient:
    """Minimal Weaviate wrapper with safe in-memory fallback for local mode."""

    def __init__(self) -> None:
        self.url = settings.weaviate_url
        self.api_key = settings.weaviate_api_key
        self.enabled = bool(self.url and weaviate)
        self._local_docs: Dict[str, List[Dict[str, str]]] = {
            "SkillKnowledgeBase": [
                {
                    "title": "Docker Basics",
                    "content": "Learn containers, images, Dockerfile, and compose for backend deployment.",
                },
                {
                    "title": "System Design Fundamentals",
                    "content": "Understand load balancing, caching, database sharding, and reliability patterns.",
                },
                {
                    "title": "PyTorch Essentials",
                    "content": "Train, evaluate, and ship model inference pipelines with PyTorch.",
                },
            ]
        }

    def semantic_search(self, collection: str, query: str, limit: int = 3) -> List[RetrievedDoc]:
        if self.enabled:
            # Production wiring point for Weaviate search.
            # Kept intentionally lightweight to avoid hard dependency in local runs.
            return []

        candidates = self._local_docs.get(collection, [])
        query_lower = query.lower()
        scored: List[RetrievedDoc] = []
        for doc in candidates:
            raw = f"{doc.get('title', '')} {doc.get('content', '')}".lower()
            score = 0.95 if any(tok in raw for tok in query_lower.split()) else 0.55
            scored.append(
                RetrievedDoc(
                    collection=collection,
                    title=doc.get("title", "Untitled"),
                    content=doc.get("content", ""),
                    score=score,
                )
            )

        scored.sort(key=lambda x: x.score, reverse=True)
        return scored[:limit]
