from __future__ import annotations

from typing import Dict, List

from ..services.job_market_service import get_market_demand
from ..vector_db.weaviate_client import CareerWeaviateClient


class MarketIntelligenceAgent:
    def __init__(self) -> None:
        self.weaviate = CareerWeaviateClient()

    def run(self, target_role: str) -> Dict[str, object]:
        market = get_market_demand(target_role)
        docs = self.weaviate.semantic_search("SkillKnowledgeBase", target_role, limit=3)
        references: List[Dict[str, object]] = [
            {
                "title": doc.title,
                "content": doc.content,
                "score": round(doc.score, 3),
            }
            for doc in docs
        ]
        return {"market_demand": market, "references": references}
