from __future__ import annotations

from typing import List

from ..config import settings

try:
    import boto3  # type: ignore
except Exception:  # pragma: no cover
    boto3 = None


class BedrockLLMService:
    """Light Bedrock wrapper with deterministic fallback.

    This preserves local development even if boto3 or Bedrock credentials are absent.
    """

    def __init__(self) -> None:
        self.region = settings.aws_region
        self.model_id = settings.bedrock_model_id

    def generate_outline(self, prompt: str, context_lines: List[str]) -> List[str]:
        if boto3 and self.region and self.model_id:
            try:
                client = boto3.client("bedrock-runtime", region_name=self.region)
                enriched = "\n".join(context_lines)
                body = {
                    "inputText": f"Prompt: {prompt}\nContext:\n{enriched}\nReturn 5 concise bullets.",
                    "textGenerationConfig": {"maxTokenCount": 350, "temperature": 0.2},
                }
                response = client.invoke_model(
                    modelId=self.model_id,
                    body=str(body).encode("utf-8"),
                    accept="application/json",
                    contentType="application/json",
                )
                payload = response.get("body")
                text = payload.read().decode("utf-8") if payload else ""
                bullets = [line.strip("- •\t ") for line in text.splitlines() if line.strip()]
                return bullets[:5] if bullets else self._fallback_outline(prompt, context_lines)
            except Exception:
                return self._fallback_outline(prompt, context_lines)

        return self._fallback_outline(prompt, context_lines)

    def _fallback_outline(self, prompt: str, context_lines: List[str]) -> List[str]:
        seed = [line for line in context_lines if line][:4]
        if not seed:
            seed = ["Clarify goals", "Review fundamentals", "Practice with feedback", "Build a project"]
        return [
            f"Understand the scope of: {prompt}",
            f"Start with fundamentals: {seed[0]}",
            f"Apply with hands-on work: {seed[1] if len(seed) > 1 else 'Build practical exercises'}",
            f"Validate progress weekly: {seed[2] if len(seed) > 2 else 'Run mock evaluations'}",
            f"Ship a visible outcome: {seed[3] if len(seed) > 3 else 'Publish a portfolio artifact'}",
        ]
