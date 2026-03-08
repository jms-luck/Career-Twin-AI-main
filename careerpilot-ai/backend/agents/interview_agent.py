from __future__ import annotations

from typing import Dict, List

from ..services.llm_service import BedrockLLMService


class InterviewCoachAgent:
    def __init__(self) -> None:
        self.llm = BedrockLLMService()

    def run(self, prompt: str, context_topics: List[str]) -> Dict[str, object]:
        outline = self.llm.generate_outline(prompt, context_topics)
        question = f"Interview prompt: {prompt}"
        feedback = (
            "Focus on clarity, trade-offs, and measurable impact. "
            "Use STAR for behavioral and structured reasoning for technical answers."
        )
        return {
            "question": question,
            "ideal_answer_outline": outline,
            "feedback": feedback,
        }
