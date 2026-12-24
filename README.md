# Project F — AI-Assisted IVR Flow Builder and Simulator

A local-first application for visually designing, validating, versioning and simulating Interactive Voice Response (IVR) flows.

## Features

- Visual drag-and-connect IVR flow editor.
- Six node types: prompt, collect, ai_intent, branch, transfer and end.
- Server-side graph validation and bounded retry handling.
- Flow versioning, switching and publishing.
- Browser-based simulator using authenticated WebSockets.
- Local Qwen 2.5 3B intent classification through Ollama.
- English, Hindi and Hinglish classification.
- Structured model response validation and confidence checks.
- Caching, invalid-response retry and deterministic rules fallback.
- SQLite persistence, execution traces and analytics.
- Docker deployment and GitHub Actions CI.

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | React 19, Vite 8 |
| Visual editor | React Flow |
| Backend | Python 3.14, FastAPI |
| Validation | Pydantic |
| Database | SQLite, SQLAlchemy |
| Communication | REST, WebSockets |
| Authentication | JWT |
| Local AI | Ollama, Qwen 2.5 3B |
| Backend tests | Pytest, HTTPX |
| Frontend tests | Vitest, React Testing Library |
| Linting | Ruff |
| Deployment | Docker, Docker Compose |
| CI | GitHub Actions |

## Architecture

Browser → React Frontend → FastAPI Backend

The backend contains:
- Authentication and REST APIs
- Flow repository and version management
- Graph validator
- IVR runtime engine
- WebSocket session manager
- AI intent service
- Ollama/Qwen integration
- Rule-based fallback
- SQLite persistence

Flows are stored as JSON graph data. The runtime interprets the graph rather than relying on flow-specific hardcoded server logic.


## Prerequisites

- Docker Desktop with host networking enabled.
- Ollama running on the host.
- Qwen 2.5 3B downloaded in Ollama.
- Node.js 24 and npm for frontend development.
- Python 3.14 for backend development.

## Docker Quick Start

Download the model:

    ollama pull qwen2.5:3b
    ollama list

Configure environment variables:

    cp .env.example .env
    openssl rand -hex 32

Edit `.env` and configure:

- `APP_TOKEN_SECRET`: a unique random secret.
- `DEMO_USER_PASSWORD`: a strong password.
- `DEMO_USER_EMAIL`: your demo login email.
- `OLLAMA_TIMEOUT_SECONDS`: inference timeout, default 10 seconds.

Never commit or share `.env`.

The current Compose configuration uses host networking so the API container can reach Ollama at `http://localhost:11434`. Enable host networking in Docker Desktop.

Build and start:

    docker compose config --quiet
    docker compose up --build -d api
    docker compose ps
    curl http://127.0.0.1:8000/health

Open the production application:

**http://127.0.0.1:8000/**

The multi-stage Docker build compiles React with Node and packages the generated static assets with FastAPI. The frontend and API are served from the same origin.

SQLite data is stored in the named volume `ivr_database`. Avoid `docker compose down -v` unless you intentionally want to delete the database volume.

## Local Frontend Development

The Docker API can remain running while Vite serves the frontend separately:

    cd frontend
    npm ci
    npm run dev

Open **http://127.0.0.1:5173/**.

Vite proxies `/api`, including WebSocket requests, and `/health` to the backend at port 8000.

## Backend Development

From the repository root:

    python3.14 -m venv .venv
    source .venv/bin/activate
    pip install -r backend/requirements.txt
    ruff check backend
    pytest -q

Validate the sample flows:

    cd backend
    PYTHONPATH=. python -m scripts.validate_flows

## Frontend Tests and Build

From `frontend/`:

    npm ci
    npm test
    npm run build
    npm audit

The production build is written to `frontend/dist/`.

## API Reference

Interactive API documentation:

- http://127.0.0.1:8000/docs
- http://127.0.0.1:8000/openapi.json

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/auth/login` | Authenticate and issue JWT |
| GET | `/api/auth/me` | Current user |
| GET | `/api/flows` | List flows |
| POST | `/api/flows` | Create flow |
| GET | `/api/flows/{flow_id}` | Retrieve flow |
| GET | `/api/flows/{flow_id}/versions` | List versions |
| POST | `/api/flows/{flow_id}/versions` | Create version |
| GET | `/api/flows/{flow_id}/versions/{version_number}` | Retrieve version |
| POST | `/api/flows/{flow_id}/versions/{version_number}/publish` | Publish version |
| POST | `/api/sessions` | Create simulation session |
| GET | `/api/sessions` | List sessions |
| GET | `/api/sessions/{session_id}` | Retrieve session |
| GET | `/api/sessions/{session_id}/events` | Retrieve execution events |
| GET | `/api/flows/{flow_id}/analytics` | Retrieve flow analytics |
| GET | `/health` | Health check |

### WebSocket protocol

Endpoint:

`/api/sessions/{session_id}/ws`

The client authenticates first with a JWT, then sends caller input as JSON. The server emits authentication acknowledgements, input requests, runtime events, completion messages and errors.

Example authentication message:

    {"type":"auth","token":"<JWT>"}

Example caller input:

    {"type":"input","text":"Haan bilkul, I can pay by Friday."}

## AI Classification and Reliability

The local model is `qwen2.5:3b`. Example supported intents are `yes`, `no`, `callback` and `unclear`.

The AI service provides:

1. Version-aware, bounded in-memory caching.
2. Structured JSON response validation.
3. Allowed-intent validation.
4. Confidence-threshold enforcement.
5. One retry for invalid model responses.
6. Configurable inference timeout.
7. Rule-based classification when the model times out or becomes unavailable.
8. Fallback-edge routing when classification remains uncertain.

The default timeout is ten seconds, configured with `OLLAMA_TIMEOUT_SECONDS`. The HTTP client and outer asynchronous deadline use the same value.

Caller text is treated as untrusted data. The model classifies intent but cannot independently select graph nodes or execute transfers. The runtime uses saved flow edges to determine the next node.

Silence is handled by collect-node timeout and `no_input` routing rather than sending empty text to the model.

## Reports and Measured Results

Available reports:

- `reports/AI_EVALUATION.md`
- `reports/AI_EVALUATION.json`
- `reports/LOAD_TEST_50_SESSIONS.md`
- `reports/LOAD_TEST_50_SESSIONS.json`
- `docs/DESIGN.md`
- `docs/PREDICTION.md`
- `docs/DEMO_GUIDE.md`

### Historical AI evaluation

The recorded 60-example evaluation used a three-second timeout:

| Metric | Result |
|---|---:|
| Model-only accuracy | 91.67% (55/60) |
| Effective AI pipeline accuracy | 93.33% (56/60) |
| Rule-based accuracy | 58.33% (35/60) |
| Model latency p50 | 692.147 ms |
| Model latency p95 | 757.766 ms |
| Recorded fallback rate | 0% |

These are historical measured results from that evaluation configuration. The application timeout was later raised to ten seconds. The 60-example benchmark has not yet been rerun under the new timeout.

Four live Docker-backed smoke tests after the timeout update correctly classified affirmative, negative, callback and unrelated inputs through the model path. These tests do not replace the full evaluation.

### WebSocket concurrency test

The recorded deterministic load test completed 50 out of 50 sessions and verified event persistence.

AI inference was excluded, so this is not a benchmark of concurrent Ollama inference or production-scale capacity.

## Limitations

- The AI evaluation uses 60 synthetic caller utterances.
- The 50-session load test excludes AI inference.
- Model latency depends on hardware, model loading and system load.
- The application simulates IVR calls; it does not place real telephone calls.
- A successful smoke test does not guarantee that every inference will avoid fallback.
- Docker host networking is used for local Ollama integration.

## Security

- Keep `.env` private.
- Use a unique application token secret and strong demo password.
- Do not commit credentials, database files or local model files.
- Treat caller text and model output as untrusted input.

## License

No license has been declared in this repository.
