# IVR 50-Session Concurrency Load Test

Generated: 2026-12-24T08:43:29.744138+00:00

## 1. Configuration

- Target URL: http://127.0.0.1:8000
- Requested sessions: 50
- Concurrency: 50
- Flow type: deterministic prompt / collect / end
- AI inference: excluded to isolate WebSocket performance
- Python: 3.14.10
- Platform: macOS-26.6.2-arm64-arm-64bit-Mach-O

## 2. Session Results

| Metric | Result |
|---|---:|
| Requested sessions | 50 |
| Sessions created | 50 |
| WebSocket attempts | 50 |
| Successfully completed | 50 |
| Creation failures | 0 |
| WebSocket failures | 0 |
| Completion rate | 100.0% |

## 3. Latency

| Measurement | p50 (ms) | p95 (ms) | Mean (ms) |
|---|---:|---:|---:|
| Session WebSocket execution | 287.726 | 350.391 | 262.545 |
| WebSocket connection | 37.457 | 267.706 | 78.132 |
| Session creation | 88.904 | 137.729 | 88.951 |

## 4. Throughput

- WebSocket execution duration: 0.391 seconds
- Completed sessions per second: 127.806

## 5. Persistence Verification

- Persisted sessions for load-test flow: 50
- Persisted ended sessions: 50
- Persisted runtime events: 200
- Expected events for successful sessions: 200
- Persistence verification passed: True

## 6. Failures

No session creation or WebSocket failures were recorded.

## 7. Interpretation and Scope

This test exercised the actual authenticated REST and WebSocket session paths with concurrent synthetic callers. It also verified session status and event persistence using the flow analytics API.

The load flow deliberately excludes AI inference. This isolates session and WebSocket concurrency from model latency. It is not a benchmark of concurrent Ollama inference, external network capacity, or production-scale deployment.

The results apply to the local machine and configuration recorded in the JSON report.
