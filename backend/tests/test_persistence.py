import asyncio

from app.core.database import build_engine, create_tables
from app.engine.runtime import RuntimeEngine
from app.services.session_repository import SessionRepository
from sqlalchemy.orm import sessionmaker


def sample_persistent_flow():
    return {
        "flow_id": "persistence_test",
        "version": 1,
        "start": "welcome",
        "nodes": {
            "welcome": {
                "type": "prompt",
                "text": "Welcome to the persistence test.",
                "next": "collect_reply",
            },
            "collect_reply": {
                "type": "collect",
                "timeout_seconds": 5,
                "max_retries": 1,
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


def test_session_and_events_survive_database_restart(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'persistence.db'}"

    first_engine = build_engine(database_url)
    create_tables(first_engine)

    factory = sessionmaker(
        bind=first_engine,
        expire_on_commit=False,
        autoflush=False,
    )

    flow_data = sample_persistent_flow()
    runtime = RuntimeEngine()
    session_id = "persistent-session-001"

    with factory() as database:
        repository = SessionRepository(database)

        version_id = repository.create_flow_version(
            flow_data,
            name="Persistence Test Flow",
        )

        runtime_session = runtime.create_session(
            flow_data,
            session_id=session_id,
        )

        repository.create_session(
            runtime_session,
            version_id,
        )

        async def input_provider(session, node):
            return "Persistence is working"

        async def event_sink(event):
            repository.append_event(
                runtime_session.session_id,
                event,
            )

        result = asyncio.run(
            runtime.run(
                runtime_session,
                input_provider,
                event_sink,
            )
        )

        repository.update_session(result)

        assert result.status == "ended"

    first_engine.dispose()

    restarted_engine = build_engine(database_url)
    create_tables(restarted_engine)

    restarted_factory = sessionmaker(
        bind=restarted_engine,
        expire_on_commit=False,
    )

    with restarted_factory() as database:
        repository = SessionRepository(database)

        saved_session = repository.get_session(session_id)
        saved_events = repository.list_events(session_id)
        saved_sessions = repository.list_sessions()

        assert saved_session is not None
        assert saved_session.status == "ended"
        assert saved_session.flow_version_id == version_id

        assert (
            saved_session.session_variables["caller_reply"]
            == "Persistence is working"
        )

        assert len(saved_events) == 4

        event_types = [
            event.event_type for event in saved_events
        ]

        assert "prompt" in event_types
        assert "collect_wait" in event_types
        assert "caller_input" in event_types
        assert "ended" in event_types

        assert len(saved_sessions) == 1

    restarted_engine.dispose()


def test_session_listing_supports_pagination(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'pagination.db'}"

    database_engine = build_engine(database_url)
    create_tables(database_engine)

    factory = sessionmaker(
        bind=database_engine,
        expire_on_commit=False,
    )

    flow_data = sample_persistent_flow()
    runtime = RuntimeEngine()

    with factory() as database:
        repository = SessionRepository(database)

        version_id = repository.create_flow_version(flow_data)

        for index in range(3):
            session = runtime.create_session(
                flow_data,
                session_id=f"pagination-session-{index}",
            )

            repository.create_session(session, version_id)

        all_sessions = repository.list_sessions(
            limit=10,
            offset=0,
        )

        first_page = repository.list_sessions(
            limit=2,
            offset=0,
        )

        second_page = repository.list_sessions(
            limit=2,
            offset=2,
        )

        first_ids = {session.id for session in first_page}
        second_ids = {session.id for session in second_page}

        assert len(all_sessions) == 3
        assert len(first_page) == 2
        assert len(second_page) == 1
        assert first_ids.isdisjoint(second_ids)

    database_engine.dispose()


def test_duplicate_flow_version_is_rejected(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'duplicates.db'}"

    database_engine = build_engine(database_url)
    create_tables(database_engine)

    factory = sessionmaker(bind=database_engine)
    flow_data = sample_persistent_flow()

    with factory() as database:
        repository = SessionRepository(database)

        repository.create_flow_version(flow_data)

        try:
            repository.create_flow_version(flow_data)
        except ValueError as error:
            assert "already exists" in str(error)
        else:
            raise AssertionError("Duplicate version was accepted.")

    database_engine.dispose()


def test_invalid_flow_cannot_be_saved(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'invalid.db'}"

    database_engine = build_engine(database_url)
    create_tables(database_engine)

    factory = sessionmaker(bind=database_engine)

    invalid_flow = sample_persistent_flow()
    invalid_flow["nodes"]["welcome"]["next"] = "missing_node"

    with factory() as database:
        repository = SessionRepository(database)

        try:
            repository.create_flow_version(invalid_flow)
        except ValueError as error:
            assert "Invalid flow" in str(error)
        else:
            raise AssertionError("Invalid flow was saved.")

    database_engine.dispose()
