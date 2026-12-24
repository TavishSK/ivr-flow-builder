from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import sys
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean
from time import perf_counter
from typing import Any
from urllib.parse import urlparse

import httpx
from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException

ROOT = Path(__file__).resolve().parents[2]
REPORT_DIRECTORY = ROOT / "reports"

CALLER_INPUT_PREFIX = "Synthetic load-test caller"


def percentile(values: list[float], percent: float) -> float | None:
    if not values:
        return None

    ordered = sorted(values)

    if len(ordered) == 1:
        return round(ordered[0], 3)

    position = (len(ordered) - 1) * percent / 100
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower

    result = (
        ordered[lower] * (1 - weight)
        + ordered[upper] * weight
    )

    return round(result, 3)


def latency_summary(values: list[float]) -> dict[str, Any]:
    if not values:
        return {
            "count": 0,
            "min_ms": None,
            "mean_ms": None,
            "p50_ms": None,
            "p95_ms": None,
            "max_ms": None,
        }

    return {
        "count": len(values),
        "min_ms": round(min(values), 3),
        "mean_ms": round(mean(values), 3),
        "p50_ms": percentile(values, 50),
        "p95_ms": percentile(values, 95),
        "max_ms": round(max(values), 3),
    }


def percentage(numerator: int, denominator: int) -> float:
    if denominator == 0:
        return 0.0

    return round(numerator / denominator * 100, 2)


def build_flow_payload(flow_id: str) -> dict[str, Any]:
    return {
        "flow_id": flow_id,
        "name": "50 Session Concurrency Load Test",
        "description": (
            "Synthetic deterministic flow for WebSocket "
            "and SQLite concurrency testing."
        ),
        "start": "welcome",
        "nodes": {
            "welcome": {
                "type": "prompt",
                "text": "Welcome to the concurrent session test.",
                "next": "collect_reply",
            },
            "collect_reply": {
                "type": "collect",
                "timeout_seconds": 20,
                "max_retries": 0,
                "next": "completed",
                "no_input": "no_response",
                "save_as": "caller_reply",
            },
            "completed": {
                "type": "end",
                "reason": "completed",
            },
            "no_response": {
                "type": "end",
                "reason": "no_input",
            },
        },
    }


def websocket_base_url(base_url: str) -> str:
    parsed = urlparse(base_url)

    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(
            "Base URL must be an absolute http:// or https:// URL."
        )

    scheme = "wss" if parsed.scheme == "https" else "ws"

    return f"{scheme}://{parsed.netloc}"


async def create_one_session(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    flow_id: str,
    index: int,
) -> dict[str, Any]:
    started = perf_counter()

    response = await client.post(
        "/api/sessions",
        headers=headers,
        json={
            "flow_id": flow_id,
            "version": 1,
        },
    )
    response.raise_for_status()

    body = response.json()

    return {
        "index": index,
        "session_id": body["session_id"],
        "websocket_path": body["websocket_path"],
        "creation_latency_ms": (
            perf_counter() - started
        ) * 1000,
    }


async def run_one_session(
    websocket_url: str,
    session: dict[str, Any],
    token: str,
) -> dict[str, Any]:
    session_id = session["session_id"]
    started = perf_counter()
    connection_started = perf_counter()

    event_types: list[str] = []
    input_sent = False
    authenticated = False

    try:
        async with connect(
            websocket_url,
            open_timeout=15,
            close_timeout=5,
            ping_interval=20,
            ping_timeout=20,
            max_size=1024 * 1024,
        ) as websocket:
            connection_latency_ms = (
                perf_counter() - connection_started
            ) * 1000

            await websocket.send(
                json.dumps({
                    "type": "auth",
                    "token": token,
                })
            )

            while True:
                raw_message = await asyncio.wait_for(
                    websocket.recv(),
                    timeout=30,
                )

                message = json.loads(raw_message)

                if not isinstance(message, dict):
                    raise TypeError(
                        "WebSocket server returned a non-object message."
                    )

                message_type = message.get("type")

                if message_type == "authenticated":
                    authenticated = True

                elif message_type == "error":
                    raise RuntimeError(
                        f"WebSocket rejected session: {message}"
                    )

                elif message_type == "runtime_event":
                    event = message.get("event", {})
                    event_type = event.get("event_type")

                    if isinstance(event_type, str):
                        event_types.append(event_type)

                elif message_type == "input_required":
                    if input_sent:
                        raise RuntimeError(
                            "Unexpected second input request."
                        )

                    await websocket.send(
                        json.dumps({
                            "type": "input",
                            "text": (
                                f"{CALLER_INPUT_PREFIX} "
                                f"{session['index']}"
                            ),
                        })
                    )

                    input_sent = True

                elif message_type == "runtime_error":
                    raise RuntimeError(
                        message.get(
                            "message",
                            "Unknown runtime error.",
                        )
                    )

                elif message_type == "session_completed":
                    elapsed_ms = (
                        perf_counter() - started
                    ) * 1000

                    expected_events = {
                        "prompt",
                        "collect_wait",
                        "caller_input",
                        "ended",
                    }

                    missing_events = (
                        expected_events - set(event_types)
                    )

                    completed = (
                        authenticated
                        and input_sent
                        and message.get("status") == "ended"
                        and message.get("end_reason") == "completed"
                        and not missing_events
                    )

                    return {
                        "index": session["index"],
                        "session_id": session_id,
                        "success": completed,
                        "status": message.get("status"),
                        "end_reason": message.get("end_reason"),
                        "authenticated": authenticated,
                        "input_sent": input_sent,
                        "event_types": event_types,
                        "missing_events": sorted(missing_events),
                        "websocket_latency_ms": round(
                            elapsed_ms,
                            3,
                        ),
                        "connection_latency_ms": round(
                            connection_latency_ms,
                            3,
                        ),
                        "error": (
                            None
                            if completed
                            else "Unexpected session completion."
                        ),
                    }

        raise RuntimeError(
            "WebSocket closed before session_completed."
        )

    except (
        TimeoutError,
        OSError,
        ConnectionError,
        RuntimeError,
        ValueError,
        TypeError,
        WebSocketException,
        httpx.HTTPError,
    ) as error:
        return {
            "index": session["index"],
            "session_id": session_id,
            "success": False,
            "status": None,
            "end_reason": None,
            "authenticated": authenticated,
            "input_sent": input_sent,
            "event_types": event_types,
            "missing_events": [],
            "websocket_latency_ms": round(
                (perf_counter() - started) * 1000,
                3,
            ),
            "connection_latency_ms": None,
            "error": f"{type(error).__name__}: {error}",
        }


def render_markdown(report: dict[str, Any]) -> str:
    metrics = report["results"]
    latency = metrics["session_latency_ms"]

    lines = [
        "# IVR 50-Session Concurrency Load Test",
        "",
        f"Generated: {report['generated_at']}",
        "",
        "## 1. Configuration",
        "",
        f"- Target URL: {report['configuration']['base_url']}",
        f"- Requested sessions: {metrics['requested_sessions']}",
        f"- Concurrency: {report['configuration']['concurrency']}",
        "- Flow type: deterministic prompt / collect / end",
        "- AI inference: excluded to isolate WebSocket performance",
        f"- Python: {report['environment']['python']}",
        f"- Platform: {report['environment']['platform']}",
        "",
        "## 2. Session Results",
        "",
        "| Metric | Result |",
        "|---|---:|",
        f"| Requested sessions | {metrics['requested_sessions']} |",
        f"| Sessions created | {metrics['sessions_created']} |",
        f"| WebSocket attempts | {metrics['websocket_attempts']} |",
        f"| Successfully completed | {metrics['sessions_completed']} |",
        f"| Creation failures | {metrics['creation_failures']} |",
        f"| WebSocket failures | {metrics['websocket_failures']} |",
        f"| Completion rate | {metrics['completion_rate_percent']}% |",
        "",
        "## 3. Latency",
        "",
        "| Measurement | p50 (ms) | p95 (ms) | Mean (ms) |",
        "|---|---:|---:|---:|",
        (
            "| Session WebSocket execution | "
            f"{latency['p50_ms']} | {latency['p95_ms']} | "
            f"{latency['mean_ms']} |"
        ),
        (
            "| WebSocket connection | "
            f"{metrics['connection_latency_ms']['p50_ms']} | "
            f"{metrics['connection_latency_ms']['p95_ms']} | "
            f"{metrics['connection_latency_ms']['mean_ms']} |"
        ),
        (
            "| Session creation | "
            f"{metrics['creation_latency_ms']['p50_ms']} | "
            f"{metrics['creation_latency_ms']['p95_ms']} | "
            f"{metrics['creation_latency_ms']['mean_ms']} |"
        ),
        "",
        "## 4. Throughput",
        "",
        f"- WebSocket execution duration: {metrics['execution_duration_seconds']} seconds",
        f"- Completed sessions per second: {metrics['completed_sessions_per_second']}",
        "",
        "## 5. Persistence Verification",
        "",
        f"- Persisted sessions for load-test flow: {metrics['persisted_sessions']}",
        f"- Persisted ended sessions: {metrics['persisted_ended_sessions']}",
        f"- Persisted runtime events: {metrics['persisted_events']}",
        f"- Expected events for successful sessions: {metrics['expected_events']}",
        f"- Persistence verification passed: {metrics['persistence_verified']}",
        "",
        "## 6. Failures",
        "",
    ]

    if report["failures"]:
        for failure in report["failures"]:
            lines.append(
                f"- Session {failure.get('session_id', 'not created')}: "
                f"{failure.get('error', 'Unknown failure')}"
            )
    else:
        lines.append("No session creation or WebSocket failures were recorded.")

    lines.extend([
        "",
        "## 7. Interpretation and Scope",
        "",
        (
            "This test exercised the actual authenticated REST and WebSocket "
            "session paths with concurrent synthetic callers. It also verified "
            "session status and event persistence using the flow analytics API."
        ),
        "",
        (
            "The load flow deliberately excludes AI inference. This isolates "
            "session and WebSocket concurrency from model latency. It is not "
            "a benchmark of concurrent Ollama inference, external network "
            "capacity, or production-scale deployment."
        ),
        "",
        (
            "The results apply to the local machine and configuration recorded "
            "in the JSON report."
        ),
        "",
    ])

    return "\n".join(lines)


async def run_load_test(args: argparse.Namespace) -> dict[str, Any]:
    if args.sessions < 1 or args.sessions > 500:
        raise ValueError("--sessions must be between 1 and 500.")

    if args.concurrency < 1 or args.concurrency > 500:
        raise ValueError("--concurrency must be between 1 and 500.")

    if args.concurrency > args.sessions:
        raise ValueError("--concurrency cannot exceed --sessions.")

    base_url = args.base_url.rstrip("/")
    ws_base_url = websocket_base_url(base_url)

    limits = httpx.Limits(
        max_connections=max(args.concurrency + 10, 20),
        max_keepalive_connections=max(args.concurrency + 10, 20),
    )

    timeout = httpx.Timeout(
        connect=15,
        read=30,
        write=30,
        pool=15,
    )

    creation_results: list[dict[str, Any]] = []
    creation_failures: list[dict[str, Any]] = []
    websocket_results: list[dict[str, Any]] = []

    creation_latencies: list[float] = []

    async with httpx.AsyncClient(
        base_url=base_url,
        timeout=timeout,
        limits=limits,
    ) as client:
        print("Authenticating load-test client...")

        login = await client.post(
            "/api/auth/login",
            json={
                "email": args.email,
                "password": args.password,
            },
        )
        login.raise_for_status()

        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        print("PASS: Authentication succeeded.")

        flow_id = (
            "load_test_"
            + datetime.now(UTC).strftime("%Y%m%d_%H%M%S_%f")
        )

        print(f"Creating load-test flow: {flow_id}")

        flow_response = await client.post(
            "/api/flows",
            headers=headers,
            json=build_flow_payload(flow_id),
        )
        flow_response.raise_for_status()

        print("PASS: Load-test flow created.")

        print(
            f"\nCreating {args.sessions} sessions "
            f"with concurrency {args.concurrency}..."
        )

        creation_started = perf_counter()

        creation_semaphore = asyncio.Semaphore(args.concurrency)

        async def create_limited(index: int):
            async with creation_semaphore:
                return await create_one_session(
                    client,
                    headers,
                    flow_id,
                    index,
                )

        raw_creation_results = await asyncio.gather(
            *(
                create_limited(index)
                for index in range(1, args.sessions + 1)
            ),
            return_exceptions=True,
        )

        creation_duration = perf_counter() - creation_started

        for index, result in enumerate(
            raw_creation_results,
            start=1,
        ):
            if isinstance(result, BaseException):
                creation_failures.append({
                    "index": index,
                    "session_id": None,
                    "error": (
                        f"{type(result).__name__}: {result}"
                    ),
                })
            else:
                creation_results.append(result)
                creation_latencies.append(
                    result["creation_latency_ms"]
                )

        print(
            f"Created {len(creation_results)}/{args.sessions} sessions "
            f"in {creation_duration:.3f} seconds."
        )

        if not creation_results:
            raise RuntimeError(
                "No sessions were created; cannot perform WebSocket test."
            )

        print(
            f"\nStarting {len(creation_results)} WebSocket sessions "
            f"with concurrency {args.concurrency}..."
        )

        ws_semaphore = asyncio.Semaphore(args.concurrency)
        execution_started = perf_counter()

        async def run_limited(session: dict[str, Any]):
            async with ws_semaphore:
                return await run_one_session(
                    ws_base_url + session["websocket_path"],
                    session,
                    token,
                )

        websocket_results = await asyncio.gather(
            *(
                run_limited(session)
                for session in creation_results
            ),
        )

        execution_duration = perf_counter() - execution_started

        for result in websocket_results:
            state = "PASS" if result["success"] else "FAIL"
            print(
                f"[{state}] Session {result['index']:02d}: "
                f"{result['session_id']} "
                f"({result['websocket_latency_ms']:.2f} ms)"
            )

        print("\nVerifying database persistence...")

        session_list_response = await client.get(
            "/api/sessions",
            headers=headers,
            params={
                "limit": 100,
                "offset": 0,
            },
        )
        session_list_response.raise_for_status()

        session_items = session_list_response.json()["items"]

        expected_ids = {
            session["session_id"]
            for session in creation_results
        }

        persisted_items = [
            item for item in session_items
            if item["session_id"] in expected_ids
        ]

        persisted_ids = {
            item["session_id"] for item in persisted_items
        }

        analytics_response = await client.get(
            f"/api/flows/{flow_id}/analytics",
            headers=headers,
        )
        analytics_response.raise_for_status()

        analytics = analytics_response.json()

    successful_results = [
        result for result in websocket_results
        if result["success"]
    ]

    failed_websocket_results = [
        result for result in websocket_results
        if not result["success"]
    ]

    session_latencies = [
        result["websocket_latency_ms"]
        for result in successful_results
    ]

    connection_latencies = [
        result["connection_latency_ms"]
        for result in successful_results
        if result["connection_latency_ms"] is not None
    ]

    persisted_ended = sum(
        item["status"] == "ended"
        for item in persisted_items
    )

    persisted_events = analytics["events"]["total"]

    expected_events = len(successful_results) * 4

    persistence_verified = (
        len(persisted_ids) == len(creation_results)
        and persisted_ended == len(successful_results)
        and persisted_events >= expected_events
    )

    total_failures = (
        len(creation_failures)
        + len(failed_websocket_results)
    )

    report = {
        "report_title": "IVR 50-Session Concurrency Load Test",
        "generated_at": datetime.now(UTC).isoformat(),
        "configuration": {
            "base_url": base_url,
            "sessions_requested": args.sessions,
            "concurrency": args.concurrency,
            "flow_id": flow_id,
            "flow_type": "deterministic_prompt_collect_end",
            "ai_inference_included": False,
        },
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "results": {
            "requested_sessions": args.sessions,
            "sessions_created": len(creation_results),
            "websocket_attempts": len(websocket_results),
            "sessions_completed": len(successful_results),
            "creation_failures": len(creation_failures),
            "websocket_failures": len(failed_websocket_results),
            "total_failures": total_failures,
            "completion_rate_percent": percentage(
                len(successful_results),
                args.sessions,
            ),
            "creation_duration_seconds": round(
                creation_duration,
                3,
            ),
            "execution_duration_seconds": round(
                execution_duration,
                3,
            ),
            "completed_sessions_per_second": round(
                len(successful_results) / execution_duration,
                3,
            ) if execution_duration > 0 else 0.0,
            "creation_latency_ms": latency_summary(
                creation_latencies
            ),
            "session_latency_ms": latency_summary(
                session_latencies
            ),
            "connection_latency_ms": latency_summary(
                connection_latencies
            ),
            "persisted_sessions": len(persisted_items),
            "persisted_ended_sessions": persisted_ended,
            "persisted_events": persisted_events,
            "expected_events": expected_events,
            "persistence_verified": persistence_verified,
        },
        "failures": (
            creation_failures + failed_websocket_results
        ),
        "sessions": websocket_results,
        "analytics_snapshot": analytics,
    }

    all_sessions_passed = (
        len(creation_results) == args.sessions
        and len(successful_results) == args.sessions
        and total_failures == 0
        and persistence_verified
    )

    report["results"]["all_sessions_passed"] = all_sessions_passed

    return report


async def async_main(args: argparse.Namespace) -> int:
    report = await run_load_test(args)

    REPORT_DIRECTORY.mkdir(
        parents=True,
        exist_ok=True,
    )

    json_path = REPORT_DIRECTORY / "LOAD_TEST_50_SESSIONS.json"
    markdown_path = REPORT_DIRECTORY / "LOAD_TEST_50_SESSIONS.md"

    json_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    markdown_path.write_text(
        render_markdown(report),
        encoding="utf-8",
    )

    results = report["results"]

    print("\n========== 50-SESSION LOAD TEST SUMMARY ==========")
    print(f"Requested sessions: {results['requested_sessions']}")
    print(f"Created sessions: {results['sessions_created']}")
    print(f"Completed sessions: {results['sessions_completed']}")
    print(f"Creation failures: {results['creation_failures']}")
    print(f"WebSocket failures: {results['websocket_failures']}")
    print(f"Completion rate: {results['completion_rate_percent']}%")
    print(
        "Session latency p50/p95: "
        f"{results['session_latency_ms']['p50_ms']} / "
        f"{results['session_latency_ms']['p95_ms']} ms"
    )
    print(
        "Connection latency p50/p95: "
        f"{results['connection_latency_ms']['p50_ms']} / "
        f"{results['connection_latency_ms']['p95_ms']} ms"
    )
    print(
        "Completed sessions/second: "
        f"{results['completed_sessions_per_second']}"
    )
    print(
        "Persisted sessions/events: "
        f"{results['persisted_sessions']} / "
        f"{results['persisted_events']}"
    )
    print(
        "Persistence verified: "
        f"{results['persistence_verified']}"
    )
    print(
        "All sessions passed: "
        f"{results['all_sessions_passed']}"
    )
    print("\nReports generated:")
    print(json_path)
    print(markdown_path)

    return 0 if results["all_sessions_passed"] else 1


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run concurrent IVR WebSocket sessions."
    )

    parser.add_argument(
        "--base-url",
        default=os.getenv(
            "IVR_BASE_URL",
            "http://127.0.0.1:8000",
        ),
    )
    parser.add_argument(
        "--email",
        default=os.getenv(
            "DEMO_USER_EMAIL",
            "demo@ivr.local",
        ),
    )
    parser.add_argument(
        "--password",
        default=os.getenv(
            "DEMO_USER_PASSWORD",
            "DemoPass123!",
        ),
    )
    parser.add_argument(
        "--sessions",
        type=int,
        default=50,
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=50,
    )

    args = parser.parse_args()

    try:
        exit_code = asyncio.run(async_main(args))
    except (
        ValueError,
        RuntimeError,
        httpx.HTTPError,
        OSError,
        WebSocketException,
    ) as error:
        print(
            f"LOAD TEST ABORTED: {type(error).__name__}: {error}",
            file=sys.stderr,
        )
        raise SystemExit(1) from error

    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
