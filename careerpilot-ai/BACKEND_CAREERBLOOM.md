 ./, . <# CareerBloom AI Backend (Restructured)

## What Was Added

This backend now supports an agentic architecture while preserving existing endpoints in `backend/main.py`.

New modular structure:

- `backend/api/`
- `backend/agents/`
- `backend/services/`
- `backend/database/`
- `backend/vector_db/`

## New Core Endpoints

- `POST /profiles/import`
- `POST /skills/analyze`
- `GET /skills/{user_id}`
- `POST /roadmap/generate`
- `GET /roadmap/{user_id}`
- `POST /progress/update`
- `POST /interview/mock`

## Agent Orchestration

Implemented orchestrator: `backend/agents/orchestrator.py`

Agent responsibilities:

- `ProfileAgent`: imports coding profile data from supported platforms.
- `SkillAnalysisAgent`: infers skill set and confidence.
- `MarketIntelligenceAgent`: retrieves role demand and reference docs.
- `GapAnalysisAgent`: computes skill gaps.
- `RoadmapPlannerAgent`: builds adaptive weekly roadmap.
- `ProgressMonitoringAgent`: decides when roadmap should be regenerated.
- `RecommendationAgent`: retrieves skill resources.
- `InterviewCoachAgent`: generates mock interview guidance.

## Data Layer

- Existing MongoDB progress/todo storage remains active.
- New in-memory repository stores imported profile, skills analysis, and roadmap for API retrieval.
- Schema files for relational mapping are in `backend/database/models.py` and `backend/database/schemas.py`.

## AWS and Weaviate Readiness

Added environment settings in `backend/config.py`:

- `AWS_REGION`
- `BEDROCK_MODEL_ID`
- `WEAVIATE_URL`
- `WEAVIATE_API_KEY`
- `COGNITO_USER_POOL_ID`
- `COGNITO_CLIENT_ID`

EventBridge-compatible publisher:

- `backend/services/event_service.py`

Weaviate semantic client wrapper:

- `backend/vector_db/weaviate_client.py`

## Legacy Compatibility

Existing routes in `backend/main.py` were kept and new routers were included, so old frontend flows continue to work.

## Run Commands

```powershell
conda activate aws
cd c:\Users\meena\Desktop\aws_hack\V4\careerpilot-ai
pip install -r requirements.txt
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8010
```

## Notes

- Bedrock and EventBridge calls are fail-safe and degrade to local behavior if AWS config is not provided.
- Weaviate wrapper includes a local fallback so development works without external services.
