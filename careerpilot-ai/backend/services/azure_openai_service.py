from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

import httpx

from ..config import settings


class AzureOpenAIRoadmapService:
    """Generates roadmap plans with Azure OpenAI chat completions."""

    def __init__(self) -> None:
        self.endpoint = (settings.azure_openai_endpoint or "").rstrip("/")
        self.api_key = settings.azure_openai_api_key or ""
        self.deployment = settings.azure_openai_deployment or ""
        self.api_version = settings.azure_openai_api_version or "2024-02-15-preview"

    @property
    def configured(self) -> bool:
        return bool(self.endpoint and self.api_key and self.deployment)

    def generate_roadmap(self, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not self.configured:
            return None

        url = (
            f"{self.endpoint}/openai/deployments/{self.deployment}/chat/completions"
            f"?api-version={self.api_version}"
        )

        system_prompt = (
            "You are CareerBloom AI roadmap planner. "
            "Return only strict JSON with keys: roadmap_summary and tasks. "
            "tasks must be an array of objects with keys: week, title, focus_skill, estimated_hours, status. "
            "status must be planned."
        )

        user_prompt = {
            "instruction": "Generate a personalized weekly roadmap using context.",
            "context": payload,
            "constraints": {
                "keep_weeks": int(payload.get("weeks", 6)),
                "focus_on_priority_skills": True,
                "status": "planned",
                "estimated_hours_range": [5, 16],
            },
        }

        body = {
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(user_prompt)},
            ],
            "temperature": 0.2,
            "max_tokens": 1200,
            "response_format": {"type": "json_object"},
        }

        headers = {
            "Content-Type": "application/json",
            "api-key": self.api_key,
        }

        try:
            with httpx.Client(timeout=30.0) as client:
                response = client.post(url, json=body, headers=headers)
            if response.status_code >= 400:
                return None

            outer = response.json()
            content = ((outer.get("choices") or [{}])[0].get("message") or {}).get("content")
            if not content or not isinstance(content, str):
                return None

            parsed = json.loads(content)
            if not isinstance(parsed, dict):
                return None
            return parsed
        except Exception:
            return None
