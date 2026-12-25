import csv
import hashlib
import io
import json
import re
import zipfile
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from uuid import uuid4

import httpx
from docx.opc.exceptions import PackageNotFoundError
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from openpyxl.utils.exceptions import InvalidFileException
from pypdf.errors import PdfReadError
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from kombu.exceptions import OperationalError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    refresh_token_expiry,
    verify_password,
)
from app.db import get_db
from app.models import (
    AuditEvent,
    Chunk,
    Document,
    Invitation,
    RefreshToken,
    Report,
    ResearchSession,
    User,
    Workspace,
)
from app.schemas import (
    AuditEventResponse,
    AuthResponse,
    CitationResponse,
    DocumentResponse,
    InvitationAcceptRequest,
    InvitationRequest,
    InvitationResponse,
    InvitationStatusResponse,
    LoginRequest,
    MemberResponse,
    PasswordChangeRequest,
    RefreshRequest,
    RefreshResponse,
    RegisterRequest,
    ReportRequest,
    ReportResponse,
    ResearchHistoryResponse,
    ResearchRequest,
    ResearchResponse,
    RoleUpdateRequest,
    UserResponse,
    WorkspaceResponse,
    WorkspaceUpdateRequest,
)
from app.services.audit import record_audit
from app.services.embeddings import embed_texts, serialize_embedding
from app.services.extraction import (
    SUPPORTED_EXTENSIONS,
    extract_sections,
    make_chunks,
    validate_upload,
)
from app.services.file_security import scan_upload
from app.services.research import generate_grounded_findings, plan_research
from app.services.retrieval import retrieve

router = APIRouter(prefix="/api")
bearer = HTTPBearer(auto_error=False)
MAX_HISTORY_ITEMS = 100
INVITATION_LIFETIME_DAYS = 7


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in to continue.")
    subject = decode_access_token(credentials.credentials)
    if subject is None or not subject.isdigit():
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Your session is invalid or expired.")
    user = db.get(User, int(subject))
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Your account is no longer available.")
    return user


def require_role(user: User, *roles: str) -> None:
    if user.role not in roles:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your workspace role cannot perform this action.")


def issue_refresh_token(db: Session, user: User) -> str:
    raw_token = create_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_refresh_token(raw_token),
            expires_at=refresh_token_expiry(),
        )
    )
    return raw_token


def auth_response(db: Session, user: User) -> AuthResponse:
    refresh_token = issue_refresh_token(db, user)
    record_audit(db, user, "auth.session_created", "session")
    db.commit()
    return AuthResponse(
        access_token=create_access_token(str(user.id)),
        refresh_token=refresh_token,
        user=user,
    )


def as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def append_research_audit(
    db: Session,
    user: User,
    question: str,
    mode: str,
    citation_count: int,
) -> ResearchSession:
    research_session = ResearchSession(
        workspace_id=user.workspace_id,
        user_id=user.id,
        question=question,
        answer="",
        mode=mode,
        citations_json="[]",
    )
    db.add(research_session)
    db.flush()
    record_audit(
        db,
        user,
        "research.completed",
        "research",
        research_session.id,
        {"mode": mode, "citation_count": citation_count},
    )
    return research_session


@router.post("/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> AuthResponse:
    email = str(payload.email).lower()
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists.")
    workspace = Workspace(name=payload.workspace_name.strip())
    user = User(email=email, hashed_password=hash_password(payload.password), role="owner")
    workspace.users.append(user)
    db.add(workspace)
    try:
        db.flush()
        refresh_token = issue_refresh_token(db, user)
        record_audit(db, user, "workspace.created", "workspace", workspace.id)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "This account could not be created.") from error
    db.refresh(user)
    return AuthResponse(access_token=create_access_token(str(user.id)), refresh_token=refresh_token, user=user)


@router.post("/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    user = db.scalar(select(User).where(User.email == str(payload.email).lower()))
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Email or password is incorrect.")
    return auth_response(db, user)


@router.post("/auth/refresh", response_model=RefreshResponse)
def refresh_session(payload: RefreshRequest, db: Session = Depends(get_db)) -> RefreshResponse:
    token_hash = hash_refresh_token(payload.refresh_token)
    stored = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if (
        stored is None
        or stored.revoked_at is not None
        or as_utc(stored.expires_at) <= datetime.now(timezone.utc)
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Your refresh session is invalid or expired.")
    user = db.get(User, stored.user_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Your account is no longer available.")
    stored.revoked_at = datetime.now(timezone.utc)
    new_refresh_token = issue_refresh_token(db, user)
    record_audit(db, user, "auth.session_rotated", "session", stored.id)
    db.commit()
    return RefreshResponse(
        access_token=create_access_token(str(user.id)),
        refresh_token=new_refresh_token,
    )


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    payload: RefreshRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> None:
    stored = db.scalar(
        select(RefreshToken).where(
            RefreshToken.user_id == user.id,
            RefreshToken.token_hash == hash_refresh_token(payload.refresh_token),
        )
    )
    if stored is not None and stored.revoked_at is None:
        stored.revoked_at = datetime.now(timezone.utc)
        record_audit(db, user, "auth.session_revoked", "session", stored.id)
        db.commit()


@router.post("/auth/change-password", response_model=AuthResponse)
def change_password(
    payload: PasswordChangeRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> AuthResponse:
    if not verify_password(payload.current_password, user.hashed_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Your current password is incorrect.")
    if verify_password(payload.new_password, user.hashed_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Choose a new password different from the current one.")
    user.hashed_password = hash_password(payload.new_password)
    for session in db.scalars(
        select(RefreshToken).where(
            RefreshToken.user_id == user.id,
            RefreshToken.revoked_at.is_(None),
        )
    ):
        session.revoked_at = datetime.now(timezone.utc)
    record_audit(db, user, "auth.password_changed", "user", user.id)
    db.flush()
    return auth_response(db, user)


@router.get("/auth/me", response_model=UserResponse)
def me(user: User = Depends(current_user)) -> User:
    return user


@router.get("/workspaces/current", response_model=WorkspaceResponse)
def current_workspace(
    user: User = Depends(current_user), db: Session = Depends(get_db)
) -> Workspace:
    workspace = db.get(Workspace, user.workspace_id)
    if workspace is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found.")
    return workspace


@router.patch("/workspaces/current", response_model=WorkspaceResponse)
def rename_workspace(
    payload: WorkspaceUpdateRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> Workspace:
    require_role(user, "owner", "admin")
    workspace = db.get(Workspace, user.workspace_id)
    if workspace is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found.")
    workspace.name = payload.name.strip()
    record_audit(db, user, "workspace.renamed", "workspace", workspace.id)
    db.commit()
    db.refresh(workspace)
    return workspace


@router.get("/workspaces/current/members", response_model=list[MemberResponse])
def list_members(
    user: User = Depends(current_user), db: Session = Depends(get_db)
) -> list[User]:
    return list(
        db.scalars(
            select(User)
            .where(User.workspace_id == user.workspace_id)
            .order_by(User.created_at.asc())
        )
    )


@router.patch("/workspaces/current/members/{member_id}", response_model=MemberResponse)
def update_member_role(
    member_id: int,
    payload: RoleUpdateRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> User:
    require_role(user, "owner", "admin")
    member = db.scalar(
        select(User).where(
            User.id == member_id,
            User.workspace_id == user.workspace_id,
        )
    )
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace member not found.")
    if member.role == "owner":
        raise HTTPException(status.HTTP_409_CONFLICT, "The workspace owner role cannot be changed here.")
    if user.role == "admin" and member.role == "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the owner can change an administrator's role.")
    previous_role = member.role
    member.role = payload.role
    record_audit(
        db,
        user,
        "workspace.member_role_changed",
        "user",
        member.id,
        {"previous_role": previous_role, "role": payload.role},
    )
    db.commit()
    db.refresh(member)
    return member


@router.delete("/workspaces/current/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(
    member_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> None:
    require_role(user, "owner", "admin")
    member = db.scalar(
        select(User).where(
            User.id == member_id,
            User.workspace_id == user.workspace_id,
        )
    )
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace member not found.")
    if member.role == "owner":
        raise HTTPException(status.HTTP_409_CONFLICT, "The workspace owner cannot be removed.")
    if user.role == "admin" and member.role == "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the owner can remove an administrator.")
    if member.id == user.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "You cannot remove your own account.")
    record_audit(db, user, "workspace.member_removed", "user", member.id)
    db.delete(member)
    db.commit()


@router.post("/workspaces/current/invitations", response_model=InvitationResponse, status_code=status.HTTP_201_CREATED)
def create_invitation(
    payload: InvitationRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    require_role(user, "owner", "admin")
    email = str(payload.email).lower()
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This email already belongs to an account.")
    pending = db.scalar(
        select(Invitation.id).where(
            Invitation.workspace_id == user.workspace_id,
            Invitation.email == email,
            Invitation.accepted_at.is_(None),
            Invitation.expires_at > datetime.now(timezone.utc),
        )
    )
    if pending is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "An active invitation already exists for this email.")
    if user.role == "admin" and payload.role == "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the owner can invite administrators.")
    raw_token = create_refresh_token()
    invitation = Invitation(
        workspace_id=user.workspace_id,
        invited_by_id=user.id,
        email=email,
        role=payload.role,
        token_hash=hash_refresh_token(raw_token),
        expires_at=datetime.now(timezone.utc) + timedelta(days=INVITATION_LIFETIME_DAYS),
    )
    db.add(invitation)
    db.flush()
    record_audit(db, user, "workspace.invitation_created", "invitation", invitation.id, {"role": payload.role})
    db.commit()
    db.refresh(invitation)
    return {
        "id": invitation.id,
        "email": invitation.email,
        "role": invitation.role,
        "token": raw_token,
        "expires_at": invitation.expires_at,
    }


@router.get(
    "/workspaces/current/invitations",
    response_model=list[InvitationStatusResponse],
)
def list_invitations(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[Invitation]:
    require_role(user, "owner", "admin")
    return list(
        db.scalars(
            select(Invitation)
            .where(
                Invitation.workspace_id == user.workspace_id,
                Invitation.accepted_at.is_(None),
                Invitation.expires_at > datetime.now(timezone.utc),
            )
            .order_by(Invitation.created_at.desc())
        )
    )


@router.delete("/workspaces/current/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_invitation(
    invitation_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> None:
    require_role(user, "owner", "admin")
    invitation = db.scalar(
        select(Invitation).where(
            Invitation.id == invitation_id,
            Invitation.workspace_id == user.workspace_id,
            Invitation.accepted_at.is_(None),
        )
    )
    if invitation is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pending invitation not found.")
    if user.role == "admin" and invitation.role == "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the owner can revoke an administrator invitation.")
    record_audit(db, user, "workspace.invitation_revoked", "invitation", invitation.id)
    db.delete(invitation)
    db.commit()


@router.post("/auth/accept-invitation", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def accept_invitation(
    payload: InvitationAcceptRequest,
    db: Session = Depends(get_db),
) -> AuthResponse:
    invitation = db.scalar(
        select(Invitation).where(Invitation.token_hash == hash_refresh_token(payload.token))
    )
    if (
        invitation is None
        or invitation.accepted_at is not None
        or as_utc(invitation.expires_at) <= datetime.now(timezone.utc)
    ):
        raise HTTPException(status.HTTP_410_GONE, "This invitation is invalid, expired, or already used.")
    if db.scalar(select(User.id).where(User.email == invitation.email)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This email already belongs to an account.")
    user = User(
        email=invitation.email,
        hashed_password=hash_password(payload.password),
        role=invitation.role,
        workspace_id=invitation.workspace_id,
    )
    db.add(user)
    try:
        db.flush()
        refresh_token = issue_refresh_token(db, user)
        invitation.accepted_at = datetime.now(timezone.utc)
        record_audit(db, user, "workspace.invitation_accepted", "invitation", invitation.id)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "The invitation could not be accepted.") from error
    db.refresh(user)
    return AuthResponse(access_token=create_access_token(str(user.id)), refresh_token=refresh_token, user=user)


@router.get("/documents", response_model=list[DocumentResponse])
def list_documents(
    user: User = Depends(current_user), db: Session = Depends(get_db)
) -> list[Document]:
    return list(
        db.scalars(
            select(Document)
            .where(Document.workspace_id == user.workspace_id)
            .order_by(Document.created_at.desc())
        )
    )


@router.get("/documents/{document_id}/download")
def download_source_document(
    document_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.workspace_id == user.workspace_id,
        )
    )
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found.")
    if not Path(document.file_path).is_file():
        raise HTTPException(status.HTTP_410_GONE, "The original document is no longer available.")
    record_audit(db, user, "document.downloaded", "document", document.id)
    db.commit()
    media_types = {
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".csv": "text/csv",
        ".txt": "text/plain",
        ".md": "text/markdown",
    }
    return FileResponse(
        document.file_path,
        media_type=media_types.get(Path(document.filename).suffix.lower(), "application/octet-stream"),
        filename=Path(document.filename).name,
        content_disposition_type="attachment",
    )


async def extract_document_content(filename: str, content: bytes) -> list[tuple[str, str]]:
    try:
        validate_upload(filename, content)
        return extract_sections(filename, content)
    except (
        ValueError,
        UnicodeDecodeError,
        csv.Error,
        zipfile.BadZipFile,
        PackageNotFoundError,
        InvalidFileException,
        PdfReadError,
        OSError,
    ) as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error)) from error


async def check_malware(content: bytes) -> str:
    try:
        return scan_upload(content)
    except ValueError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error)) from error
    except RuntimeError as error:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(error)) from error


async def build_chunks(filename: str, content: bytes, workspace_id: int) -> list[Chunk]:
    sections = await extract_document_content(filename, content)
    passages = make_chunks(sections)
    if not passages:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "No readable text was found in the file.")
    try:
        vectors = await embed_texts([text for _, text in passages])
    except (httpx.HTTPError, KeyError, ValueError) as error:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "The configured embedding provider failed; the document was not indexed.",
        ) from error
    return [
        Chunk(
            workspace_id=workspace_id,
            locator=locator[:160],
            content=text,
            embedding_json=serialize_embedding(vectors[index]) if vectors else None,
            embedding_vector=vectors[index] if vectors else None,
        )
        for index, (locator, text) in enumerate(passages)
    ]


@router.post("/documents/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> Document:
    if user.role == "viewer":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Viewer accounts cannot upload documents.")
    filename = Path((file.filename or "").replace("\\", "/")).name
    extension = Path(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "This file type is not supported.")
    settings = get_settings()
    content = await file.read(settings.max_upload_bytes + 1)
    if not content:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The uploaded file is empty.")
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "File size exceeds the configured limit.")
    digest = hashlib.sha256(content).hexdigest()
    exists = db.scalar(
        select(Document.id).where(
            Document.workspace_id == user.workspace_id,
            Document.content_hash == digest,
        )
    )
    if exists is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This file is already in your workspace.")
    if settings.task_queue_enabled:
        try:
            validate_upload(filename, content)
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error)) from error
    scan_status = await check_malware(content)
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    stored_path = settings.upload_dir / f"{uuid4().hex}{extension}"
    stored_path.write_bytes(content)
    document = Document(
        workspace_id=user.workspace_id,
        filename=filename[:255],
        content_hash=digest,
        file_path=str(stored_path),
        status="queued" if settings.task_queue_enabled else "processing",
        chunk_count=0,
    )
    try:
        db.add(document)
        db.flush()
        record_audit(
            db,
            user,
            "document.uploaded",
            "document",
            document.id,
            {"filename": document.filename, "size_bytes": len(content), "scan_status": scan_status},
        )
        db.commit()
        db.refresh(document)
    except IntegrityError as error:
        db.rollback()
        stored_path.unlink(missing_ok=True)
        raise HTTPException(status.HTTP_409_CONFLICT, "This file is already in your workspace.") from error
    except SQLAlchemyError as error:
        db.rollback()
        stored_path.unlink(missing_ok=True)
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "The document could not be saved; try again.",
        ) from error
    if settings.task_queue_enabled:
        try:
            from workers.document_tasks import process_document

            process_document.delay(document.id)
        except (ImportError, OperationalError, OSError, RuntimeError) as error:
            document.status = "failed"
            document.error_message = "The document worker could not be reached."
            db.commit()
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "The document is stored but the worker queue is unavailable. Retry indexing later.",
            ) from error
    else:
        try:
            chunks = await build_chunks(filename, content, user.workspace_id)
            document.chunks = chunks
            document.chunk_count = len(chunks)
            document.status = "indexed"
            record_audit(db, user, "document.indexed", "document", document.id)
            db.commit()
            db.refresh(document)
        except HTTPException as error:
            document.status = "failed"
            document.error_message = str(error.detail)[:1000]
            db.commit()
            raise
        except SQLAlchemyError as error:
            db.rollback()
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "The document could not be indexed; remove it and retry.",
            ) from error
    return document


@router.post("/documents/{document_id}/reprocess", response_model=DocumentResponse)
async def reprocess_document(
    document_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> Document:
    if user.role == "viewer":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Viewer accounts cannot reprocess documents.")
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.workspace_id == user.workspace_id,
        )
    )
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found.")
    if document.status not in {"failed", "indexed"}:
        raise HTTPException(status.HTTP_409_CONFLICT, "This document cannot be retried in its current state.")
    document.status = "queued" if get_settings().task_queue_enabled else "processing"
    document.error_message = None
    db.commit()
    if get_settings().task_queue_enabled:
        try:
            from workers.document_tasks import process_document

            process_document.delay(document.id)
        except (ImportError, OperationalError, OSError, RuntimeError) as error:
            document.status = "failed"
            document.error_message = "The document worker could not be reached."
            db.commit()
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, document.error_message) from error
    else:
        if document.status == "indexed":
            db.query(Chunk).filter(Chunk.document_id == document.id).delete()
        try:
            content = Path(document.file_path).read_bytes()
        except OSError as error:
            document.status = "failed"
            document.error_message = "The stored upload is missing and cannot be retried."
            db.commit()
            raise HTTPException(status.HTTP_410_GONE, document.error_message) from error
        chunks = await build_chunks(document.filename, content, user.workspace_id)
        document.chunks = chunks
        document.chunk_count = len(chunks)
        document.status = "indexed"
        record_audit(db, user, "document.reprocessed", "document", document.id)
        db.commit()
    db.refresh(document)
    return document


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> None:
    if user.role == "viewer":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Viewer accounts cannot delete documents.")
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.workspace_id == user.workspace_id,
        )
    )
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found.")
    stored_path = Path(document.file_path)
    record_audit(db, user, "document.deleted", "document", document.id, {"filename": document.filename})
    db.delete(document)
    db.commit()
    stored_path.unlink(missing_ok=True)


@router.post("/research", response_model=ResearchResponse)
async def research(
    payload: ResearchRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> ResearchResponse:
    question = re.sub(r"\s+", " ", payload.question).strip()
    plan = plan_research(question)
    has_vectors = db.scalar(
        select(Chunk.id)
        .where(Chunk.workspace_id == user.workspace_id, Chunk.embedding_json.is_not(None))
        .limit(1)
    ) is not None
    aggregated: dict[int, dict] = {}
    try:
        for subquestion in plan:
            vectors = await embed_texts([subquestion]) if has_vectors else None
            matches = retrieve(
                db,
                user.workspace_id,
                subquestion,
                vectors[0] if vectors else None,
                limit=MAX_HISTORY_ITEMS,
            )
            for match in matches:
                chunk_id = match["chunk"].id
                if chunk_id not in aggregated or match["score"] > aggregated[chunk_id]["score"]:
                    aggregated[chunk_id] = match
    except (httpx.HTTPError, KeyError, ValueError) as error:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "The configured AI provider failed; no answer was generated.",
        ) from error
    results = sorted(aggregated.values(), key=lambda item: item["score"], reverse=True)[:8]
    hybrid_active = bool(has_vectors and get_settings().openai_api_key)
    citations: list[CitationResponse] = []
    answer: str
    mode = "hybrid" if hybrid_active else "keyword"
    if results:
        try:
            findings = await generate_grounded_findings(question, results)
        except (httpx.HTTPError, KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
            raise HTTPException(
                status.HTTP_502_BAD_GATEWAY,
                "The configured language model failed to return verifiable evidence.",
            ) from error
        if findings is not None:
            referenced = sorted(
                {evidence["citation"] for finding in findings for evidence in finding["evidence"]}
            )
            citation_ids: dict[int, int] = {}
            for citation_index in referenced:
                result = results[citation_index - 1]
                matching_evidence = next(
                    evidence
                    for finding in findings
                    for evidence in finding["evidence"]
                    if evidence["citation"] == citation_index
                )
                citation_ids[citation_index] = len(citations) + 1
                citations.append(
                    CitationResponse(
                        index=len(citations) + 1,
                        document_id=result["document"].id,
                        filename=result["document"].filename,
                        locator=result["chunk"].locator,
                        excerpt=matching_evidence["quote"],
                        score=result["score"],
                    )
                )
            answer = "\n\n".join(
                finding["claim"]
                + " "
                + "".join(
                    f"[{citation_ids[evidence['citation']]}]"
                    for evidence in finding["evidence"]
                )
                for finding in findings
            )
            if not findings:
                answer = "I couldn't verify a supported finding against an exact passage in this workspace."
            mode = "hybrid-grounded" if hybrid_active else "keyword-grounded"
        else:
            answer = (
                "I found relevant source passages. Review the cited evidence below; "
                "the configured AI provider is not available, so no synthesized answer was generated."
            )
            citations = [
                CitationResponse(
                    index=index,
                    document_id=result["document"].id,
                    filename=result["document"].filename,
                    locator=result["chunk"].locator,
                    excerpt=result["excerpt"],
                    score=result["score"],
                )
                for index, result in enumerate(results, start=1)
            ]
            mode = "hybrid-extractive" if hybrid_active else "keyword-extractive"
    else:
        answer = "I couldn't find supporting passages in this workspace, so I can't answer from its documents."

    session = append_research_audit(db, user, question, mode, len(citations))
    session.answer = answer
    session.citations_json = json.dumps(
        [citation.model_dump() for citation in citations],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    db.commit()
    return ResearchResponse(
        id=session.id,
        answer=answer,
        mode=mode,
        citations=citations,
        plan=plan,
    )


@router.get("/research/history", response_model=list[ResearchHistoryResponse])
def research_history(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[ResearchSession]:
    return list(
        db.scalars(
            select(ResearchSession)
            .where(ResearchSession.workspace_id == user.workspace_id)
            .order_by(ResearchSession.created_at.desc())
            .limit(MAX_HISTORY_ITEMS)
        )
    )


@router.get("/research/history/{research_id}", response_model=ResearchResponse)
def get_research(
    research_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> ResearchResponse:
    session = db.scalar(
        select(ResearchSession).where(
            ResearchSession.id == research_id,
            ResearchSession.workspace_id == user.workspace_id,
        )
    )
    if session is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Research session not found.")
    return ResearchResponse(
        id=session.id,
        answer=session.answer,
        mode=session.mode,
        citations=json.loads(session.citations_json),
        plan=plan_research(session.question),
    )


@router.post("/reports", response_model=ReportResponse, status_code=status.HTTP_201_CREATED)
def create_report(
    payload: ReportRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> Report:
    session = db.scalar(
        select(ResearchSession).where(
            ResearchSession.id == payload.research_id,
            ResearchSession.workspace_id == user.workspace_id,
        )
    )
    if session is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Research session not found.")
    citations = json.loads(session.citations_json)
    title = (payload.title or session.question[:250]).strip()
    content = (
        f"# {title}\n\n"
        f"**Research question:** {session.question}\n\n"
        f"**Answer:** {session.answer}\n\n"
        f"## Sources\n\n"
        + (
            "\n".join(
                f"{item['index']}. **{item['filename']} — {item['locator']}**\n\n"
                f"   > {item['excerpt']}\n"
                for item in citations
            )
            if citations
            else "No supporting citations were found.\n"
        )
    )
    report = Report(
        workspace_id=user.workspace_id,
        user_id=user.id,
        title=title[:255],
        content=content,
    )
    db.add(report)
    db.flush()
    record_audit(db, user, "report.created", "report", report.id)
    db.commit()
    db.refresh(report)
    return report


@router.get("/reports", response_model=list[ReportResponse])
def list_reports(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[Report]:
    return list(
        db.scalars(
            select(Report)
            .where(Report.workspace_id == user.workspace_id)
            .order_by(Report.created_at.desc())
            .limit(MAX_HISTORY_ITEMS)
        )
    )


@router.get("/reports/{report_id}/download")
def download_report(
    report_id: int,
    file_format: str = "md",
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> Response:
    report = db.scalar(
        select(Report).where(
            Report.id == report_id,
            Report.workspace_id == user.workspace_id,
        )
    )
    if report is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Report not found.")
    safe_title = re.sub(r"[^a-zA-Z0-9_-]+", "-", report.title).strip("-")[:60] or "cortex-report"
    if file_format == "md":
        body = report.content.encode("utf-8")
        media_type = "text/markdown; charset=utf-8"
        filename = f"{safe_title}.md"
    elif file_format == "pdf":
        buffer = io.BytesIO()
        styles = getSampleStyleSheet()
        story = [
            Paragraph(escape(line.lstrip("# ").replace("**", "")), styles["BodyText"])
            for line in report.content.splitlines()
            if line.strip()
        ]
        story_with_spacing = []
        for paragraph in story:
            story_with_spacing.extend([paragraph, Spacer(1, 8)])
        SimpleDocTemplate(buffer, pagesize=letter).build(story_with_spacing)
        body = buffer.getvalue()
        media_type = "application/pdf"
        filename = f"{safe_title}.pdf"
    else:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Choose 'md' or 'pdf' format.")
    record_audit(db, user, "report.downloaded", "report", report.id, {"format": file_format})
    db.commit()
    return Response(
        content=body,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/admin/audit-logs", response_model=list[AuditEventResponse])
def list_audit_events(
    limit: int = 50,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    require_role(user, "owner", "admin")
    if not 1 <= limit <= 200:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Limit must be between 1 and 200.")
    events = db.scalars(
        select(AuditEvent)
        .where(AuditEvent.workspace_id == user.workspace_id)
        .order_by(AuditEvent.created_at.desc())
        .limit(limit)
    )
    return [
        {
            "id": event.id,
            "user_id": event.user_id,
            "action": event.action,
            "resource_type": event.resource_type,
            "resource_id": event.resource_id,
            "details": json.loads(event.details_json),
            "created_at": event.created_at,
        }
        for event in events
    ]


@router.get("/admin/analytics")
def workspace_analytics(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    require_role(user, "owner", "admin")
    documents = db.scalar(
        select(func.count(Document.id)).where(Document.workspace_id == user.workspace_id)
    ) or 0
    passages = db.scalar(
        select(func.count(Chunk.id)).where(Chunk.workspace_id == user.workspace_id)
    ) or 0
    members = db.scalar(
        select(func.count(User.id)).where(User.workspace_id == user.workspace_id)
    ) or 0
    research_count = db.scalar(
        select(func.count(ResearchSession.id)).where(
            ResearchSession.workspace_id == user.workspace_id
        )
    ) or 0
    failed_documents = db.scalar(
        select(func.count(Document.id)).where(
            Document.workspace_id == user.workspace_id,
            Document.status == "failed",
        )
    ) or 0
    return {
        "documents": documents,
        "passages": passages,
        "members": members,
        "research_sessions": research_count,
        "failed_documents": failed_documents,
    }
