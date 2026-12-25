from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text


def test_upgrade_adds_platform_tables_to_existing_sqlite_database(tmp_path, monkeypatch):
    database_path = tmp_path / "existing.sqlite"
    old_engine = create_engine(f"sqlite:///{database_path}")
    with old_engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE workspaces "
                "(id INTEGER PRIMARY KEY, name VARCHAR(120) NOT NULL, created_at DATETIME NOT NULL)"
            )
        )
        connection.execute(
            text(
                "CREATE TABLE users "
                "(id INTEGER PRIMARY KEY, email VARCHAR(320) NOT NULL, "
                "hashed_password VARCHAR(255) NOT NULL, role VARCHAR(32) NOT NULL, "
                "workspace_id INTEGER NOT NULL, created_at DATETIME NOT NULL)"
            )
        )
        connection.execute(
            text(
                "CREATE TABLE documents "
                "(id INTEGER PRIMARY KEY, workspace_id INTEGER NOT NULL, filename VARCHAR(255) NOT NULL, "
                "content_hash VARCHAR(64) NOT NULL, file_path VARCHAR(512) NOT NULL, "
                "status VARCHAR(32) NOT NULL, chunk_count INTEGER NOT NULL, created_at DATETIME NOT NULL)"
            )
        )
        connection.execute(
            text(
                "CREATE TABLE chunks "
                "(id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL, workspace_id INTEGER NOT NULL, "
                "content TEXT NOT NULL, locator VARCHAR(160) NOT NULL, embedding_json TEXT)"
            )
        )

    import app.db as db_module
    from app.core.config import get_settings

    monkeypatch.setattr(db_module, "engine", old_engine)
    monkeypatch.setattr(get_settings(), "database_url", f"sqlite:///{database_path}")
    config = Config("backend/alembic.ini")

    command.upgrade(config, "head")

    inspector = inspect(old_engine)
    assert {
        "audit_events",
        "invitations",
        "refresh_tokens",
        "reports",
        "research_sessions",
    }.issubset(set(inspector.get_table_names()))
    assert "error_message" in {
        column["name"] for column in inspector.get_columns("documents")
    }
    assert "embedding_vector" in {
        column["name"] for column in inspector.get_columns("chunks")
    }
    old_engine.dispose()
