import io

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.core.config import get_settings
from app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "upload_dir", tmp_path / "uploads")
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)
    app = create_app(initialize_schema=False)

    def override_get_db():
        with TestingSession() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def register(client: TestClient, email: str = "researcher@example.com") -> str:
    response = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "local-test-password",
            "workspace_name": "Acme Research",
        },
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def test_register_login_and_workspace(client: TestClient):
    token = register(client)
    headers = {"Authorization": f"Bearer {token}"}

    assert client.get("/api/auth/me", headers=headers).json()["email"] == "researcher@example.com"
    assert client.get("/api/workspaces/current", headers=headers).json()["name"] == "Acme Research"
    login = client.post(
        "/api/auth/login",
        json={"email": "researcher@example.com", "password": "local-test-password"},
    )
    assert login.status_code == 200
    assert client.post(
        "/api/auth/login",
        json={"email": "researcher@example.com", "password": "wrong-password"},
    ).status_code == 401


def test_upload_research_and_tenant_isolation(client: TestClient):
    token = register(client)
    headers = {"Authorization": f"Bearer {token}"}
    file_content = b"Quarterly report: recruitment spending increased by 12 percent in Q2."

    upload = client.post(
        "/api/documents/upload",
        headers=headers,
        files={"file": ("quarterly.txt", io.BytesIO(file_content), "text/plain")},
    )
    assert upload.status_code == 201
    assert upload.json()["chunk_count"] == 1

    research = client.post(
        "/api/research",
        headers=headers,
        json={"question": "What happened to recruitment spending in Q2?"},
    )
    assert research.status_code == 200
    result = research.json()
    assert result["mode"] == "keyword-extractive"
    assert "no synthesized answer was generated" in result["answer"]
    assert result["citations"][0]["filename"] == "quarterly.txt"
    assert "12 percent" in result["citations"][0]["excerpt"]

    other_token = register(client, "other@example.com")
    assert client.get("/api/documents", headers={"Authorization": f"Bearer {other_token}"}).json() == []
    denied = client.post(
        "/api/research",
        headers={"Authorization": f"Bearer {other_token}"},
        json={"question": "What happened to recruitment spending?"},
    )
    assert denied.json()["citations"] == []


def test_refresh_rotates_and_revokes_sessions(client: TestClient):
    registration = client.post(
        "/api/auth/register",
        json={
            "email": "rotation@example.com",
            "password": "local-test-password",
            "workspace_name": "Rotation Lab",
        },
    ).json()
    headers = {"Authorization": f"Bearer {registration['access_token']}"}

    rotated = client.post(
        "/api/auth/refresh",
        json={"refresh_token": registration["refresh_token"]},
    )
    assert rotated.status_code == 200
    assert client.post(
        "/api/auth/refresh",
        json={"refresh_token": registration["refresh_token"]},
    ).status_code == 401
    assert client.post(
        "/api/auth/logout",
        headers=headers,
        json={"refresh_token": rotated.json()["refresh_token"]},
    ).status_code == 204
    assert client.post(
        "/api/auth/refresh",
        json={"refresh_token": rotated.json()["refresh_token"]},
    ).status_code == 401


def test_invitation_role_permissions_and_audit(client: TestClient):
    owner_token = register(client)
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    invitation = client.post(
        "/api/workspaces/current/invitations",
        headers=owner_headers,
        json={"email": "viewer@example.com", "role": "viewer"},
    )
    assert invitation.status_code == 201
    assert len(invitation.json()["token"]) > 32

    accepted = client.post(
        "/api/auth/accept-invitation",
        json={"token": invitation.json()["token"], "password": "viewer-password-123"},
    )
    assert accepted.status_code == 201
    viewer_headers = {"Authorization": f"Bearer {accepted.json()['access_token']}"}
    assert accepted.json()["user"]["role"] == "viewer"
    assert client.post(
        "/api/documents/upload",
        headers=viewer_headers,
        files={"file": ("notes.txt", io.BytesIO(b"private information"), "text/plain")},
    ).status_code == 403
    assert client.get("/api/admin/audit-logs", headers=viewer_headers).status_code == 403
    assert client.post(
        "/api/auth/accept-invitation",
        json={"token": invitation.json()["token"], "password": "viewer-password-123"},
    ).status_code == 410

    members = client.get("/api/workspaces/current/members", headers=owner_headers)
    assert [member["email"] for member in members.json()] == [
        "researcher@example.com",
        "viewer@example.com",
    ]
    events = client.get("/api/admin/audit-logs", headers=owner_headers).json()
    assert any(event["action"] == "workspace.invitation_created" for event in events)


def test_research_history_reports_and_workspace_analytics(client: TestClient):
    token = register(client)
    headers = {"Authorization": f"Bearer {token}"}
    upload = client.post(
        "/api/documents/upload",
        headers=headers,
        files={
            "file": (
                "quarterly.txt",
                io.BytesIO(b"Quarterly report: recruitment spending increased by 12 percent in Q2."),
                "text/plain",
            )
        },
    )
    assert upload.status_code == 201

    research = client.post(
        "/api/research",
        headers=headers,
        json={"question": "What happened to recruitment spending in Q2?"},
    )
    assert research.status_code == 200
    history_id = research.json()["id"]
    assert history_id
    assert client.get("/api/research/history", headers=headers).json()[0]["id"] == history_id
    assert client.get(f"/api/research/history/{history_id}", headers=headers).json()["citations"]

    report = client.post(
        "/api/reports",
        headers=headers,
        json={"research_id": history_id, "title": "Quarterly research"},
    )
    assert report.status_code == 201
    markdown = client.get(
        f"/api/reports/{report.json()['id']}/download",
        headers=headers,
        params={"file_format": "md"},
    )
    assert markdown.status_code == 200
    assert b"Quarterly report" in markdown.content
    pdf = client.get(
        f"/api/reports/{report.json()['id']}/download",
        headers=headers,
        params={"file_format": "pdf"},
    )
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF")
    assert client.get("/api/admin/analytics", headers=headers).json()["documents"] == 1


def test_upload_rejects_unsupported_and_duplicate_files(client: TestClient):
    token = register(client)
    headers = {"Authorization": f"Bearer {token}"}
    unsupported = client.post(
        "/api/documents/upload",
        headers=headers,
        files={"file": ("malware.exe", io.BytesIO(b"nope"), "application/octet-stream")},
    )
    assert unsupported.status_code == 415

    upload = client.post(
        "/api/documents/upload",
        headers=headers,
        files={"file": ("notes.txt", io.BytesIO(b"Project status and milestones"), "text/plain")},
    )
    assert upload.status_code == 201
    duplicate = client.post(
        "/api/documents/upload",
        headers=headers,
        files={"file": ("notes.txt", io.BytesIO(b"Project status and milestones"), "text/plain")},
    )
    assert duplicate.status_code == 409
