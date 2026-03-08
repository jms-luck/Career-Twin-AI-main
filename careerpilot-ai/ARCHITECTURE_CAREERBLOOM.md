# CareerBloom AI Target Architecture (AWS + Weaviate)

## Frontend

- Next.js + React + Tailwind (`frontend-next/`)
- Host static assets on Amazon S3 + CloudFront

## Backend

- FastAPI modular service (ECS Fargate)
- API Gateway as external entrypoint
- Async workers via AWS Lambda

## AI Agentic Layer

- Central orchestrator coordinates domain agents.
- Agents emit events for profile updates, skill score changes, and roadmap updates.

## Storage

- Aurora PostgreSQL (core relational records)
- DynamoDB (analytics and fast counters)
- S3 (raw profile snapshots)
- MongoDB (retained from legacy project for progress/todos)

## Vector Retrieval (RAG)

- Weaviate collections:
  - `JobMarketData`
  - `LearningResources`
  - `Projects`
  - `InterviewQuestions`
  - `SkillKnowledgeBase`

## Events

EventBridge event types implemented/ready:

- `profile.updated`
- `skill.score.changed`
- `roadmap.completed`
- `market.trend.updated`

## Monitoring

- CloudWatch for logs/metrics
- X-Ray tracing hooks ready to be added at API middleware and service layers
