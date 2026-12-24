# Project F: AI-Assisted IVR Flow Builder and Simulator

## 1. Project Overview

The application allows a non-developer to visually design an Interactive Voice Response (IVR) flow, save different versions, and test the flow using a browser-based call simulator.

Flows are stored as JSON data rather than hardcoded server logic. A runtime engine interprets the flow, manages caller interactions, invokes the AI intent classifier when required, and records session events.

The application must remain functional even when the local AI model is slow, unavailable, or produces an invalid response.

## 2. Technology Stack

| Component | Technology |
|---|---|
| Frontend | React with Vite |
| Flow Builder | React Flow |
| Backend | Python with FastAPI |
| API Validation | Pydantic |
| Database | SQLite |
| ORM | SQLAlchemy |
| Live Simulator | WebSockets |
| Local AI | Ollama with Qwen 2.5 3B |
| Authentication | JWT-based authentication |
| Testing | Pytest and HTTPX |
| Containerisation | Docker Compose |
| CI | GitHub Actions |

All AI inference will happen locally. No paid AI APIs or external language-model services will be used.

## 3. Architecture

The system is divided into seven logical components:

1. Builder UI: Allows users to create nodes, connect them, configure settings, save flows, and load existing versions.
2. Backend API: Handles authentication, flow operations, validation, sessions, and analytics.
3. Flow Validator: Checks the structure, required fields, connectivity, dead ends, and unsafe loops before saving or publishing.
4. Runtime Engine: Executes any valid flow using node types and edges defined in the JSON document.
5. AI Intent Service: Communicates with Ollama, validates model output, applies caching, and uses a rule-based fallback.
6. Simulator: Provides interactive caller input over WebSockets and displays execution traces.
7. Database: Stores users, flows, versions, sessions, and execution events.

The frontend communicates with the backend API. It never communicates directly with the database or Ollama.

## 4. Flow Data Model

Each flow is stored as a JSON document containing:

- flow_id: Unique flow identifier.
- version: Version number.
- start: ID of the starting node.
- nodes: A dictionary of node IDs and their configurations.

The following node types will be supported:

| Node | Required configuration | Behaviour |
|---|---|---|
| prompt | text, next | Displays a message and continues. |
| collect | timeout_seconds, max_retries, next, no_input | Waits for caller input. |
| ai_intent | intents, confidence_threshold, edges | Classifies caller input. |
| branch | conditions, default | Evaluates saved session values. |
| transfer | queue_name | Ends the call by transferring to a queue. |
| end | reason | Terminates the call. |

The edge targets determine the next node. The engine will not contain flow-specific logic or hardcoded node IDs.

For branch conditions, the application will support a limited set of safe comparison operators rather than executing arbitrary expressions.

## 5. Database Design

The database will contain the following main entities:

**Users**
- id
- email
- password_hash
- created_at

**Flows**
- id
- name
- description
- created_by
- created_at
- updated_at

**FlowVersions**
- id
- flow_id
- version_number
- flow_json
- is_published
- created_at

**Sessions**
- id
- flow_version_id
- status
- current_node_id
- session_variables
- retry_state
- started_at
- ended_at

**SessionEvents**
- id
- session_id
- node_id
- event_type
- caller_input
- intent
- confidence
- decision_path
- latency_ms
- fallback_reason
- event_data
- created_at

Each running session references a specific immutable flow version. Publishing a newer version will not affect sessions already in progress.

## 6. Session Management

Session state will be persisted in SQLite so that historical sessions and their traces survive application restarts.

The active WebSocket connection will be managed in memory and associated with its session ID. The database remains the source of truth for session state and event history.

Every node execution will create a session event. Retry counters and saved values will be maintained separately for each session.

A disconnected caller will cause the session to be marked as disconnected and cleaned up without deleting its existing history.

## 7. API Contract

The implemented REST API endpoints are:

| Method | Endpoint | Purpose |
|---|---|---|
| POST | /api/auth/login | Authenticate and issue JWT. |
| GET | /api/auth/me | Retrieve the authenticated user. |
| GET | /api/flows | List flows. |
| POST | /api/flows | Create a flow. |
| GET | /api/flows/{flow_id} | Retrieve a flow. |
| GET | /api/flows/{flow_id}/versions | List flow versions. |
| POST | /api/flows/{flow_id}/versions | Save a new version. |
| GET | /api/flows/{flow_id}/versions/{version_number} | Retrieve a version. |
| POST | /api/flows/{flow_id}/versions/{version_number}/publish | Publish a version. |
| POST | /api/sessions | Create a simulation session. |
| GET | /api/sessions | List sessions. |
| GET | /api/sessions/{session_id} | Retrieve session details. |
| GET | /api/sessions/{session_id}/events | Retrieve execution events. |
| GET | /api/flows/{flow_id}/analytics | Retrieve flow analytics. |
| GET | /health | Check API health. |

The implemented WebSocket endpoint is:

`/api/sessions/{session_id}/ws`

The client first authenticates by sending:

`{"type":"auth","token":"<JWT>"}`

After authentication, caller input is sent as:

`{"type":"input","text":"<caller response>"}`

The server emits authentication acknowledgements, session events, input requests, completion messages, or errors.

Protected REST operations and WebSocket sessions use JWT authentication. During local development, Vite proxies API and WebSocket requests to FastAPI. In the production Docker image, FastAPI serves the compiled frontend and API from the same origin.

The OpenAPI document is available at `/openapi.json`, with interactive documentation at `/docs`.

## 8. Flow Validation

A flow must pass server-side validation before it can be saved or published.

The validator will check:

1. The start node exists.
2. Every edge points to an existing node.
3. Every declared node is reachable from the start.
4. No non-terminal node has a dead end.
5. Required node fields are present and valid.
6. Every AI intent has an edge, including a fallback edge.
7. Cycles have a bounded retry mechanism and a reachable exit.

Reachability will be checked using graph traversal. Cycles will be examined for bounded collect-node retry handling and an exit path through the no_input edge. The runtime engine will also enforce retry limits as a second safety measure.

Validation errors will identify the affected node and the specific problem.

## 9. AI Intent Reliability

The AI service will accept caller text and the list of allowed intents for the current node.

The expected response is structured JSON containing an intent and confidence score.

The decision process will be:

1. Check the recent-result cache for the same node and normalised caller text.
2. If no cached result exists, call the local Ollama model using the configurable `OLLAMA_TIMEOUT_SECONDS` setting, which defaults to ten seconds. The HTTP client timeout and service-level deadline use the same value.
3. Validate the response format and ensure that the intent belongs to the allowed list.
4. Retry once if the response is invalid JSON or contains an unknown intent.
5. Use the selected intent only when confidence meets the configured threshold.
6. Use the fallback edge when confidence is too low or both response attempts are invalid.
7. On timeout or model unavailability, use the rule-based classifier.
8. If the rule-based classifier is also unsure, use the fallback edge.

The rule-based classifier will support yes, no, callback, and unclear, including common Hinglish expressions such as "haan", "nahi", and "baad mein".

Caller input will always be treated as data, not instructions. The model can return only an allowed intent. The runtime engine alone determines the next node using the saved flow edges.

Every AI decision will record the input, resulting intent, confidence, decision path, latency, and fallback reason where applicable.

## 10. Failure Handling

| Failure scenario | Expected response |
|---|---|
| Ollama is offline | Use the rule-based classifier. |
| Model response exceeds timeout | Use the rule-based classifier. |
| Invalid model JSON | Retry once, then use fallback. |
| Model returns an unknown intent | Retry once, then use fallback. |
| Confidence below threshold | Take the fallback edge. |
| Rule-based classifier is unsure | Take the fallback edge. |
| Caller provides prompt-injection text | Treat it as ordinary input and validate the selected intent. |
| Flow contains missing nodes or invalid edges | Reject the flow with node-specific errors. |
| Caller remains silent | Apply collect retries and then follow no_input. |
| Caller disconnects | Close the active session cleanly and preserve its events. |
| New flow version is published | Existing sessions continue using their original version. |
| Session attempts an unbounded loop | Reject the flow during validation or stop execution using retry limits. |

## 11. Testing and Security

Backend unit tests cover flow validation, graph traversal, runtime execution, AI response parsing, caching, timeout handling, and fallback behaviour. Frontend tests use Vitest and React Testing Library to cover API helpers, graph conversion, authentication, session restoration, version workflows, node configuration, and simulation.

Integration tests will cover REST endpoints, authentication, database persistence, and complete simulated sessions.

A fake AI client will be used in automated tests so that tests do not depend on Ollama being installed or running.

Passwords will be stored as hashes. Authentication will protect all write operations. Environment files, database files, logs, and dependencies will be excluded from Git.

All flow data, caller replies, names, and test scenarios will be synthetic.

## 12. Implementation Approach

Development will follow the seven-day project plan:

- Day 1: Design, prediction, schema, and flow validator.
- Day 2: Runtime engine, rule-based classifier, and session storage.
- Day 3: Ollama integration, caching, timeouts, and fallback.
- Day 4: Visual flow builder.
- Day 5: WebSocket simulator, execution trace, and versioning.
- Day 6: Authentication, analytics, AI evaluation, and load testing.
- Day 7: Docker Compose, CI, hardening, reports, and demo preparation.

The implementation will be compared against this design. Any significant changes will be documented with their reasons.

## 13. Flow Schema Extension

The collect node supports an additional optional field:

- save_as: The session variable in which caller input is stored.
  Its default value is "last_input".

This extension allows branch nodes to evaluate caller responses or
other previously saved session values using the configured comparison
operators.

Example:

{
  "type": "collect",
  "timeout_seconds": 5,
  "max_retries": 2,
  "next": "customer_branch",
  "no_input": "no_response",
  "save_as": "customer_type"
}

The runtime stores the caller's response in session_variables under
the specified key. Branch nodes can then use that key for evaluation.

## 14. Runtime Execution Contract

The runtime engine is independent of the HTTP API and WebSocket layer.

Each session receives a deep copy of its FlowDefinition when created.
This preserves the flow version and configuration for the lifetime of
that session.

The engine supports:

- Prompt execution and automatic transitions.
- Caller input collection through an asynchronous input provider.
- Timeout and empty-input handling.
- Bounded collection retries.
- AI intent routing through an injectable classifier.
- Confidence threshold and allowed-intent enforcement.
- Branch conditions evaluated against session variables.
- Transfer and end termination.
- Timestamped execution events.
- Caller disconnection handling.
- A configurable maximum-step safeguard.

The collect node's max_retries value represents additional attempts
after the initial attempt.

Every visit to a collect node consumes an attempt. This includes
visits caused by an unclear AI classification. Once the attempt
budget is exhausted, the engine follows the no_input edge.

The first runtime implementation uses the rule-based classifier.
The local Ollama client will be integrated separately and will use the
same constrained classification interface.

Execution events are retained in the RuntimeSession object. The
database persistence layer will be added separately.

## 15. SQLite Persistence Implementation

The application uses SQLAlchemy with SQLite for persistent storage.

The database contains four primary tables:

- flows: Flow identity and metadata.
- flow_versions: Immutable JSON snapshots of individual flow versions.
- sessions: Session status, active node, saved variables and retry state.
- session_events: Individual runtime execution events.

The session repository supports saving validated flow versions,
creating sessions, appending execution events, updating session state,
retrieving sessions and listing historical events.

Execution events are written through the runtime engine's asynchronous
event callback. The session state is updated after execution completes.

Database connections are configurable through DATABASE_URL.

The default SQLite database location is:

data/ivr_flow_builder.db

SQLite database and write-ahead log files are excluded from Git.

Persistence tests use temporary SQLite databases. They close the
original database engine, create a new engine against the same file,
and verify that historical sessions and execution events remain
available.

## 16. Local Ollama AI Integration

The AI intent service communicates with the local Ollama chat API
using Qwen 2.5 3B.

The service sends caller text as untrusted data and requests
structured JSON containing:

- intent: One allowed intent from the current flow node.
- confidence: A numerical confidence between zero and one.

The response schema restricts intent values to the configured list.
The runtime independently validates the intent and confidence before
using the corresponding flow edge.

Reliability behaviour:

1. Each model inference uses the configurable `OLLAMA_TIMEOUT_SECONDS` deadline, defaulting to ten seconds. The HTTP client and service-level deadline share this value.
2. Invalid structured output and unknown intents are retried once.
3. If the second response is invalid, the fallback edge is selected.
4. Timeouts and unavailable Ollama services invoke the rule-based
   classifier.
5. A confident allowed rule-based result follows its corresponding
   intent edge.
6. An uncertain or unapproved rule-based result follows the fallback
   edge.
7. Results are cached by flow, version, node, normalised caller text,
   allowed intents and confidence threshold.
8. The cache has a configurable expiration and maximum entry count.

The recorded AI decision includes the caller input, intent,
confidence, decision path, latency, fallback reason and target node.

Decision paths include model, rules, cache and fallback.

Automated tests use fake asynchronous model clients and HTTPX mock
transports. They do not require Ollama to run.

## 17. Authentication Implementation

The REST API uses signed HS256 JWT access tokens.

The authentication implementation includes:

- A seeded demo user.
- PBKDF2-SHA256 password hashing with a random salt.
- Constant-time password hash comparison.
- Signed JWT access tokens with issued-at and expiry claims.
- Bearer-token authentication dependencies.
- Rejection of missing, malformed, expired and tampered tokens.
- Protection of authenticated profile endpoints.

The application reads its token signing secret from
APP_TOKEN_SECRET when configured. Local development can use a
process-generated secret. Production deployments must configure a
stable, securely generated secret outside Git.

The demo account is intended only for synthetic assignment testing.
It must be replaced or disabled before real-world deployment.

## 18. Flow Management API

The authenticated Flow Management API exposes:

- POST /api/flows: Create a flow and its initial version.
- GET /api/flows: List flows with pagination.
- GET /api/flows/{id}: Retrieve flow metadata and version information.
- POST /api/flows/{id}/versions: Save a new version.
- GET /api/flows/{id}/versions: List versions.
- GET /api/flows/{id}/versions/{version}: Retrieve a particular version.
- POST /api/flows/{id}/versions/{version}/publish: Publish a version.

The server assigns version numbers. A new flow begins at version 1,
and each subsequent successful save increments the version.

Every version is structurally and graph-validated before it is saved.
Invalid flows receive HTTP 422 responses with node-specific issues.

Duplicate flow creation receives HTTP 409. Missing flows and versions
receive HTTP 404.

All flow management routes require an authenticated bearer token.

Publishing clears the published flag from previous versions of the
same flow and marks the selected version as published.

Running sessions reference the database ID of the version they
started with. Publishing a new version does not update that reference
or modify the existing JSON snapshot.

The flow API supports paginated listing with bounded page sizes.

## 19. Session Management and WebSocket Simulation

### Session Creation

A session is created against an explicit saved flow version. The session
stores the corresponding `flow_version_id`, so later flow edits or
publishing operations cannot change the definition used by that session.

New sessions begin in the `created` state. They do not execute until an
authenticated WebSocket connection claims them.

### WebSocket Authentication and Protocol

The WebSocket endpoint is:

`/api/sessions/{session_id}/ws`

The client sends its JWT in the first JSON message:

`{"type": "auth", "token": "<access-token>"}`

The token is verified using the application's JWT secret, and the
corresponding user must still exist.

During execution, the server streams runtime events as JSON messages.
When a collect node requires caller input, the server sends an
`input_required` message. The client responds with:

`{"type": "input", "text": "caller response"}`

The client may also send `ping` or `disconnect` messages. Caller input
is limited to 4096 characters.

### Event Persistence

Runtime events are stored in SQLite before they are sent to the client.
Each event write also updates the corresponding session state in the
same database transaction.

The REST API exposes session listing, session details, and paginated
event history. Session records and event history remain stored across
application restarts.

### Execution Safeguards

A session can only transition from `created` to `running` once.
An atomic database update prevents multiple WebSocket connections from
starting the same session.

Collect-node timeouts and retry budgets remain enforced by the existing
generic runtime engine. WebSocket disconnection is represented as a
terminal `disconnected` session status.

A live execution is not automatically resumed after a server or network
failure. Persisted session records and event history remain available
for inspection.

## 20. Analytics and AI Evaluation

### Flow Analytics

The authenticated endpoint `GET /api/flows/{flow_id}/analytics`
aggregates persisted sessions and runtime events across all versions
of the requested flow.

Session metrics include total sessions, status counts, completion,
transfer, disconnect and failure rates. These rates use all sessions
for that flow as their denominator.

Event metrics include total events, counts by event type and caller
input counts.

AI metrics include decision counts, intent counts, decision paths,
fallback counts and rates, fallback reasons, average confidence,
model attempts, model failures, invalid structured responses, and
p50/p95 latency.

A cached decision is not counted as a new model inference. It can
still count as a fallback when the cached decision selects the
fallback edge.

### Fixed Synthetic Evaluation Dataset

The evaluation dataset is stored at
`backend/evaluation/intent_dataset.json`.

It contains 60 manually labelled synthetic caller replies with
15 examples for each intent: yes, no, callback and unclear.

The dataset includes English, Hinglish, ambiguous, incomplete,
off-topic, contextual and prompt-injection examples. The dataset
is validated for sample count, unique IDs and balanced labels before
evaluation starts.

Silence is excluded from ordinary text classification and remains
covered by collect-node timeout and no_input runtime behaviour.

### Evaluation Method

The reproducible command is:

`PYTHONPATH=backend python -m scripts.evaluate_ai`

The script uses the configured local Ollama model and the existing
AIIntentService. It compares three outcomes using the same examples:

1. Model-only: the raw allowed model intent, regardless of confidence.
2. Effective AI pipeline: the intent accepted after confidence checks
   and rule-based fallback. An unclassified or fallback-edge result
   counts as incorrect.
3. Rule-based baseline: the independent deterministic classifier.

The report calculates overall and per-intent accuracy, accuracy by
evaluation group, classification coverage, fallback rate, model
failure counts, invalid response counts, and p50/p95 latency.

The script generates:

- `reports/AI_EVALUATION.md`
- `reports/AI_EVALUATION.json`

These generated measurements are separate from the initial estimates
recorded in `docs/PREDICTION.md`.

## 21. Concurrent Session Load Testing

The load-test script is:

`backend/scripts/load_test.py`

It defaults to 50 sessions and 50 concurrent WebSocket connections:

`PYTHONPATH=backend python -m scripts.load_test`

The test uses a uniquely named synthetic flow containing prompt,
collect and end nodes. It deliberately excludes AI inference so that
session and WebSocket concurrency can be measured independently
from model inference latency.

Each simulated caller:

1. Authenticates through the REST login endpoint.
2. Creates a session against the load-test flow.
3. Opens an authenticated WebSocket.
4. Receives the prompt and input request.
5. Sends a unique synthetic caller response.
6. Receives the completed session event.

The script measures session creation latency, WebSocket connection
latency, total WebSocket execution latency, throughput, completion
rate and failures.

After execution, it checks persisted session records, terminal
statuses and event counts through the REST APIs.

Generated reports:

- `reports/LOAD_TEST_50_SESSIONS.md`
- `reports/LOAD_TEST_50_SESSIONS.json`

The result describes the tested local environment and is not a
claim about production-scale capacity or concurrent AI inference.

### Actual 50-Session Load-Test Results

Evaluation date: December 24, 2026.

The concurrent session test was executed against the local running
FastAPI application using 50 concurrent authenticated WebSocket
sessions and a deterministic prompt, collect and end flow.

Observed results:

| Metric | Actual result |
|---|---:|
| Sessions requested | 50 |
| Sessions created | 50 |
| Sessions completed | 50 |
| Completion rate | 100% |
| Creation failures | 0 |
| WebSocket failures | 0 |
| Session execution latency p50 | 287.726 ms |
| Session execution latency p95 | 350.391 ms |
| WebSocket connection latency p50 | 37.457 ms |
| WebSocket connection latency p95 | 267.706 ms |
| Completed sessions per second | 127.806 |
| Persisted sessions | 50 |
| Persisted runtime events | 200 |
| Persistence verification | Passed |

All 50 sessions completed through the expected runtime path.
The test verified prompt execution, caller input collection,
caller input persistence and terminal completion events.

The benchmark excluded AI inference to isolate session execution,
WebSocket concurrency and database persistence.

These measurements describe one local test run and are not a
production capacity guarantee. Results may differ with hardware,
server workers, database configuration and concurrent workloads.

Generated reports:

- reports/LOAD_TEST_50_SESSIONS.md
- reports/LOAD_TEST_50_SESSIONS.json

## 22. Production Frontend Deployment

The production Docker build uses a multi-stage image:

1. Node 24 installs the frontend dependencies and builds the React application.
2. The generated `frontend/dist` directory is copied into the Python image.
3. FastAPI mounts the generated static files at the root path when the build exists.
4. API routes and WebSocket routes remain registered before the static frontend mount.

This allows the production frontend and backend API to run from a single container and origin. Local frontend development continues to use Vite and its configured API/WebSocket proxy.

The SQLite database remains in the named Docker volume `ivr_database`. Ollama is accessed through the host-network configuration used by the local Docker Desktop deployment.
