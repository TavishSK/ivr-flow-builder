from __future__ import annotations

import os
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from app.api.analytics import router as analytics_router
from app.api.auth import router as auth_router
from app.api.flows import router as flows_router
from app.api.sessions import router as sessions_router
from app.core.database import create_tables, get_db
from app.core.database import engine as default_engine
from app.core.security import hash_password
from app.engine.runtime import RuntimeEngine
from app.models.db_models import UserRecord
from app.services.ai_intent_service import AIIntentService


def create_app(
    database_engine: Engine = default_engine,
    demo_user_email: str | None = None,
    demo_user_password: str | None = None,
    token_secret: str | None = None,
) -> FastAPI:
    email = (
        demo_user_email
        or os.getenv("DEMO_USER_EMAIL", "demo@ivr.local")
    ).strip().lower()

    password = (
        demo_user_password
        or os.getenv("DEMO_USER_PASSWORD", "DemoPass123!")
    )

    secret = (
        token_secret
        or os.getenv("APP_TOKEN_SECRET")
        or secrets.token_urlsafe(32)
    )

    expiry_seconds = int(
        os.getenv("ACCESS_TOKEN_MINUTES", "60")
    ) * 60

    factory = sessionmaker(
        bind=database_engine,
        expire_on_commit=False,
        autoflush=False,
    )

    @asynccontextmanager
    async def lifespan(
        application: FastAPI,
    ) -> AsyncIterator[None]:
        create_tables(database_engine)

        with factory() as database:
            existing_user = database.get(UserRecord, email)

            if existing_user is None:
                database.add(
                    UserRecord(
                        email=email,
                        password_hash=hash_password(password),
                    )
                )
                database.commit()

        yield

    application = FastAPI(
        title="AI-Assisted IVR Flow Builder and Simulator",
        description=(
            "Visual IVR flow management, local AI intent "
            "classification and simulated call execution."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )

    application.state.token_secret = secret
    application.state.token_expiry_seconds = expiry_seconds
    application.state.database_engine = database_engine
    application.state.demo_user_email = email

    # Shared service keeps the bounded AI classification cache
    # available across sessions while remaining version-aware.
    ollama_timeout_seconds = float(
        os.getenv("OLLAMA_TIMEOUT_SECONDS", "10")
    )
    application.state.ai_intent_service = AIIntentService(
        timeout_seconds=ollama_timeout_seconds
    )
    application.state.runtime_engine = RuntimeEngine(
        ai_intent_service=application.state.ai_intent_service,
    )

    def database_dependency():
        with factory() as database:
            yield database

    application.dependency_overrides[get_db] = database_dependency

    application.include_router(auth_router)
    application.include_router(flows_router)
    application.include_router(sessions_router)
    application.include_router(analytics_router)

    @application.get("/health", tags=["System"])
    def health_check() -> dict[str, str]:
        return {
            "status": "healthy",
            "service": "ivr-flow-builder",
        }

    frontend_dist = (
        Path(__file__).resolve().parents[2]
        / "frontend"
        / "dist"
    )

    if frontend_dist.is_dir():
        application.mount(
            "/",
            StaticFiles(directory=str(frontend_dist), html=True),
            name="frontend",
        )

    return application


app = create_app()
