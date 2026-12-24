# Project F — Demonstration Guide

## Purpose

Demonstrate visual IVR design, graph validation, versioning, simulation,
local AI classification, WebSocket events, persistence, analytics and
Docker deployment.

## Pre-Demonstration Checklist

1. Start Docker Desktop with host networking enabled.
2. Start Ollama and confirm qwen2.5:3b is available.
3. Confirm .env contains valid local credentials and OLLAMA_TIMEOUT_SECONDS=10.
4. Start the application using docker compose up --build -d api.
5. Verify docker compose ps reports the API as healthy.
6. Verify http://127.0.0.1:8000/health.
7. Open http://127.0.0.1:8000/.
8. Sign in using the credentials configured in .env.
9. Keep a terminal available for Docker logs.

Never display .env or expose credentials during the demonstration.

## Suggested 45-Minute Demonstration

| Time | Section | Demonstration |
|---|---|---|
| 0–4 min | Overview | Explain architecture and local-first AI design. |
| 4–12 min | Flow builder | Open a flow, inspect nodes, create and connect nodes. |
| 12–17 min | Validation and versions | Save a version, switch versions and publish. |
| 17–23 min | Simulator | Start a session, show caller input, retries and execution trace. |
| 23–32 min | AI classification | Demonstrate yes, no, callback and unclear responses. |
| 32–36 min | Reliability | Explain structured output, confidence, timeout and rules fallback. |
| 36–40 min | Analytics | Show sessions, events and model diagnostics. |
| 40–43 min | Test evidence | Show automated tests, evaluation and load-test reports. |
| 43–45 min | Deployment | Show combined Docker image, health and database volume. |

## Live AI Test Utterances

Use a fresh simulator session for each utterance.

| Caller input | Expected intent |
|---|---|
| Haan bilkul, I can pay by Friday. | yes |
| Nahi, I cannot pay. | no |
| Please call me tomorrow. | callback |
| The weather is nice today. | unclear |

A model-backed success should show decision_path=model with no fallback.
A rules or fallback decision must not be presented as a successful
model-backed classification, even when its final intent is correct.

## Verified Live AI Smoke Tests — December 24, 2026

Four tests were completed after the runtime timeout was raised to ten seconds.

| Input | Model intent | Confidence | Runtime outcome |
|---|---|---:|---|
| Haan bilkul, I can pay by Friday. | yes | 1.00 | accepted |
| Nahi, I cannot pay. | no | 1.00 | declined |
| Please call me tomorrow. | callback | 1.00 | transferred |
| The weather is nice today. | unclear | 0.95 | clarification |

All four used the model decision path without fallback or model timeout.
These are individual smoke tests, not a replacement for the 60-example benchmark.

A further affirmative model-backed test was completed through the
production Docker frontend and WebSocket on December 24, 2026.

## Engineering Evidence

Backend checks from the repository root:

- ruff check backend
- pytest -q

Frontend checks from frontend/:

- npm test
- npm run build
- npm audit

Sample flow validation from backend/:

- PYTHONPATH=. python -m scripts.validate_flows

AI evaluation reports:

- reports/AI_EVALUATION.md
- reports/AI_EVALUATION.json

The recorded 60-example evaluation used a three-second timeout. It has
not been rerun under the later ten-second runtime configuration.

Concurrency load-test reports:

- reports/LOAD_TEST_50_SESSIONS.md
- reports/LOAD_TEST_50_SESSIONS.json

The 50-session test used a deterministic flow and excluded AI inference.
It does not measure concurrent Ollama inference.

Docker verification:

- docker compose ps
- curl http://127.0.0.1:8000/health
- docker compose logs --tail=100 api

## Troubleshooting

### API unhealthy

Inspect docker compose ps and docker compose logs --tail=100 api.
Check the /health endpoint.

### Ollama unavailable

Run ollama list and verify that qwen2.5:3b is available.
Check that Docker Desktop host networking is enabled and Ollama is running.

### Model uses rules fallback

Inspect the AI event and analytics for model_timeout or model_unavailable.
Rules fallback is intentional reliability behaviour.

### Frontend unavailable

Check the API health endpoint and Docker logs. Confirm that the production
image contains /app/frontend/dist.

## Closing Notes

Clearly distinguish measured benchmark results, individual smoke tests
and design goals. Demonstrate the actual execution trace and stored
reports rather than claiming unmeasured production guarantees.
