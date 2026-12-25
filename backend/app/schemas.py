from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    workspace_name: str = Field(min_length=2, max_length=120)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    role: str
    workspace_id: int


class AuthResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserResponse


class RefreshRequest(BaseModel):
    refresh_token: str


class RefreshResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class WorkspaceResponse(BaseModel):
    id: int
    name: str


class WorkspaceUpdateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)


class MemberResponse(BaseModel):
    id: int
    email: EmailStr
    role: str
    created_at: datetime


class RoleUpdateRequest(BaseModel):
    role: str = Field(pattern="^(admin|member|viewer)$")


class InvitationRequest(BaseModel):
    email: EmailStr
    role: str = Field(default="member", pattern="^(admin|member|viewer)$")


class InvitationResponse(BaseModel):
    id: int
    email: EmailStr
    role: str
    token: str
    expires_at: datetime


class InvitationStatusResponse(BaseModel):
    id: int
    email: EmailStr
    role: str
    expires_at: datetime
    created_at: datetime


class InvitationAcceptRequest(BaseModel):
    token: str
    password: str = Field(min_length=10, max_length=128)


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=10, max_length=128)


class DocumentResponse(BaseModel):
    id: int
    filename: str
    status: str
    error_message: str | None = None
    chunk_count: int
    created_at: datetime


class CitationResponse(BaseModel):
    index: int
    document_id: int
    filename: str
    locator: str
    excerpt: str
    score: float


class ResearchRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)


class ResearchResponse(BaseModel):
    id: int | None = None
    answer: str
    mode: str
    citations: list[CitationResponse]
    plan: list[str] = Field(default_factory=list)


class ResearchHistoryResponse(BaseModel):
    id: int
    question: str
    answer: str
    mode: str
    created_at: datetime


class ReportRequest(BaseModel):
    research_id: int
    title: str | None = Field(default=None, max_length=255)


class ReportResponse(BaseModel):
    id: int
    title: str
    created_at: datetime


class AuditEventResponse(BaseModel):
    id: int
    user_id: int | None
    action: str
    resource_type: str
    resource_id: str | None
    details: dict
    created_at: datetime
