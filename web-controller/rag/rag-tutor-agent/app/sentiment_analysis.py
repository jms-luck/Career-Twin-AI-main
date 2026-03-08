import os

from azure.ai.textanalytics import TextAnalyticsClient
from azure.core.credentials import AzureKeyCredential


class SentimentAnalyzer:
    def __init__(self) -> None:
        endpoint = os.getenv("AZURE_LANGUAGE_ENDPOINT")
        key = os.getenv("AZURE_LANGUAGE_KEY")
        self.client = None
        if endpoint and key:
            self.client = TextAnalyticsClient(endpoint=endpoint, credential=AzureKeyCredential(key))

    def analyze(self, text: str) -> dict:
        if not text.strip():
            return {
                "sentiment": "neutral",
                "confidence": "medium",
                "communication_clarity": "medium",
                "leadership": "medium",
                "stress_handling": "medium",
            }

        if self.client is None:
            return self._fallback(text)

        result = self.client.analyze_sentiment([text])[0]
        return {
            "sentiment": result.sentiment,
            "confidence": "high" if result.confidence_scores.positive >= 0.6 else "medium",
            "communication_clarity": "high" if len(text.split()) > 40 else "medium",
            "leadership": "high" if any(w in text.lower() for w in ["led", "owned", "mentored"]) else "medium",
            "stress_handling": "high" if any(w in text.lower() for w in ["deadline", "pressure", "prioritize"]) else "medium",
        }

    @staticmethod
    def _fallback(text: str) -> dict:
        lower_text = text.lower()
        confidence = "high" if any(w in lower_text for w in ["delivered", "solved", "achieved"]) else "medium"
        leadership = "high" if any(w in lower_text for w in ["led", "guided", "mentored"]) else "medium"
        stress = "high" if any(w in lower_text for w in ["deadline", "pressure", "risk"]) else "medium"
        return {
            "sentiment": "positive" if confidence == "high" else "neutral",
            "confidence": confidence,
            "communication_clarity": "high" if len(text.split()) > 45 else "medium",
            "leadership": leadership,
            "stress_handling": stress,
        }
