from app.main import create_app
from sqlalchemy import create_engine


def test_app_reads_ollama_timeout_from_environment(monkeypatch):
    monkeypatch.setenv("OLLAMA_TIMEOUT_SECONDS", "12.5")
    engine = create_engine("sqlite://")

    try:
        application = create_app(
            database_engine=engine,
            demo_user_email="test@example.test",
            demo_user_password="test-password",
            token_secret="test-token-secret",
        )

        service = application.state.ai_intent_service

        assert service.timeout_seconds == 12.5
        assert service.client.timeout_seconds == 12.5
    finally:
        engine.dispose()
