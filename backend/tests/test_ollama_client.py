import asyncio
import json

import httpx
import pytest
from app.services.ollama_client import (
    InvalidModelResponse,
    OllamaClient,
    OllamaTimeoutError,
    OllamaUnavailableError,
)


def run(coroutine):
    return asyncio.run(coroutine)


def test_ollama_client_sends_structured_json_request():
    captured = {}

    async def handler(request):
        captured["url"] = str(request.url)
        captured["payload"] = json.loads(request.content)

        return httpx.Response(
            200,
            json={
                "message": {
                    "content": json.dumps({
                        "intent": "yes",
                        "confidence": 0.95,
                    })
                }
            },
        )

    client = OllamaClient(
        transport=httpx.MockTransport(handler)
    )

    result = run(
        client.classify_intent(
            "Haan bilkul",
            ["yes", "no", "callback", "unclear"],
        )
    )

    assert captured["url"].endswith("/api/chat")
    assert captured["payload"]["model"] == "qwen2.5:3b"
    assert captured["payload"]["stream"] is False
    assert captured["payload"]["options"]["temperature"] == 0

    schema = captured["payload"]["format"]

    assert schema["type"] == "object"
    assert schema["properties"]["intent"]["enum"] == [
        "yes",
        "no",
        "callback",
        "unclear",
    ]

    assert result.intent == "yes"
    assert result.confidence == 0.95


def test_ollama_client_rejects_invalid_json():
    async def handler(request):
        return httpx.Response(
            200,
            json={
                "message": {
                    "content": "This is not JSON"
                }
            },
        )

    client = OllamaClient(
        transport=httpx.MockTransport(handler)
    )

    with pytest.raises(InvalidModelResponse):
        run(
            client.classify_intent(
                "Yes",
                ["yes", "no"],
            )
        )


def test_ollama_client_rejects_unknown_intent():
    async def handler(request):
        return httpx.Response(
            200,
            json={
                "message": {
                    "content": json.dumps({
                        "intent": "transfer_manager",
                        "confidence": 0.99,
                    })
                }
            },
        )

    client = OllamaClient(
        transport=httpx.MockTransport(handler)
    )

    with pytest.raises(InvalidModelResponse):
        run(
            client.classify_intent(
                "Transfer me",
                ["yes", "no"],
            )
        )


def test_ollama_client_rejects_invalid_confidence():
    async def handler(request):
        return httpx.Response(
            200,
            json={
                "message": {
                    "content": json.dumps({
                        "intent": "yes",
                        "confidence": 1.5,
                    })
                }
            },
        )

    client = OllamaClient(
        transport=httpx.MockTransport(handler)
    )

    with pytest.raises(InvalidModelResponse):
        run(
            client.classify_intent(
                "Yes",
                ["yes", "no"],
            )
        )


def test_ollama_server_error_is_reported_as_unavailable():
    async def handler(request):
        return httpx.Response(
            503,
            json={"error": "Model service unavailable"},
        )

    client = OllamaClient(
        transport=httpx.MockTransport(handler)
    )

    with pytest.raises(OllamaUnavailableError):
        run(
            client.classify_intent(
                "Yes",
                ["yes", "no"],
            )
        )


def test_ollama_transport_timeout_is_reported():
    async def handler(request):
        raise httpx.ReadTimeout(
            "Simulated model timeout",
            request=request,
        )

    client = OllamaClient(
        timeout_seconds=0.01,
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(OllamaTimeoutError):
        run(
            client.classify_intent(
                "Yes",
                ["yes", "no"],
            )
        )


def test_ollama_client_uses_environment_base_url(monkeypatch):
    monkeypatch.setenv(
        "OLLAMA_BASE_URL",
        "http://ollama:11434/",
    )

    client = OllamaClient()

    assert client.base_url == "http://ollama:11434"


def test_ollama_client_explicit_base_url_overrides_environment(
    monkeypatch,
):
    monkeypatch.setenv(
        "OLLAMA_BASE_URL",
        "http://ollama:11434",
    )

    client = OllamaClient(
        base_url="http://localhost:11434/",
    )

    assert client.base_url == "http://localhost:11434"


def test_ollama_client_default_timeout_is_ten_seconds():
    client = OllamaClient()

    assert client.timeout_seconds == 10.0
