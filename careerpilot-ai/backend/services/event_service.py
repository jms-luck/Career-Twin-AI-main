from __future__ import annotations

import json
from typing import Dict

from ..config import settings

try:
    import boto3  # type: ignore
except Exception:  # pragma: no cover
    boto3 = None


def emit_domain_event(event_type: str, detail: Dict[str, object]) -> bool:
    """Emit EventBridge event when AWS is configured, otherwise no-op success."""
    if not (boto3 and settings.aws_region):
        return True

    try:
        client = boto3.client("events", region_name=settings.aws_region)
        client.put_events(
            Entries=[
                {
                    "Source": "careerbloom.ai",
                    "DetailType": event_type,
                    "Detail": json.dumps(detail),
                    "EventBusName": "default",
                }
            ]
        )
        return True
    except Exception:
        return False
