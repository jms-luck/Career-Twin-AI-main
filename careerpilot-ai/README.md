# CareerPilot AI

## Database (MongoDB)

The backend now stores progress data in MongoDB.

- Configure values in `.env` (already supported by backend startup).
- `MONGODB_URI` (default: `mongodb://127.0.0.1:27017`)
- `MONGODB_DB` (default: `careerpilot_ai`)

Example `.env`:

```env
MONGODB_URI=mongodb://127.0.0.1:27017
MONGODB_DB=careerpilot_ai
GITHUB_API_TOKEN=
```

`GITHUB_API_TOKEN` is optional, but recommended for higher GitHub API rate limits.

## Run Backend

```bash
pip install -r requirements.txt
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8010
```

## Run Frontend (React)

```bash
cd frontend-react
npm install
npm run dev -- --host 127.0.0.1 --port 5511
```

Open `http://127.0.0.1:5511`.

## New Agentic CareerBloom APIs

The backend now includes modular API routes with an agent orchestration layer.

- `POST /profiles/import`
- `POST /skills/analyze`
- `GET /skills/{user_id}`
- `POST /roadmap/generate`
- `GET /roadmap/{user_id}`
- `POST /progress/update`
- `POST /interview/mock`

Detailed architecture notes:

- `BACKEND_CAREERBLOOM.md`
- `ARCHITECTURE_CAREERBLOOM.md`

## Career Insights API

Use GitHub and LeetCode usernames to fetch coding/project signals:

```http
POST /career-insights
```

Example body:

```json
{
	"github_username": "torvalds",
	"leetcode_username": "leetcode_user"
}
```
