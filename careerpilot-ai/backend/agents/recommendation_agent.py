from __future__ import annotations

from typing import List

from ..vector_db.weaviate_client import CareerWeaviateClient


class RecommendationAgent:
    def __init__(self) -> None:
        self.weaviate = CareerWeaviateClient()

    def recommend_topics(self, query: str) -> List[str]:
        docs = self.weaviate.semantic_search("SkillKnowledgeBase", query, limit=3)
        return [doc.title for doc in docs]
