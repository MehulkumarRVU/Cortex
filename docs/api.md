# API overview

Interactive OpenAPI documentation is available at `/docs` while the API is running. Unless noted, routes below are prefixed with `/api`. Protected routes require `Authorization: Bearer <access_token>`.

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/auth/register`, `/auth/login` | Register or sign in; return access and refresh tokens |
| `POST` | `/auth/refresh`, `/auth/logout` | Rotate a refresh token or revoke the presented session |
| `POST` | `/auth/change-password` | Change a password and issue a new session |
| `POST` | `/auth/accept-invitation` | Accept an invitation using its one-time link token |
| `GET` | `/auth/me` | Resolve the authenticated account and role |
| `GET`, `PATCH` | `/workspaces/current` | View or rename the current workspace |
| `GET`, `PATCH`, `DELETE` | `/workspaces/current/members[/{member_id}]` | List members, change roles, or remove a member (role-gated) |
| `POST`, `GET`, `DELETE` | `/workspaces/current/invitations[/{invitation_id}]` | Create, list, or revoke invitations (role-gated) |
| `GET` | `/documents` | List workspace documents and processing status |
| `POST` | `/documents/upload` | Upload, validate, and index a supported document |
| `GET` | `/documents/{id}/download` | Download a workspace source file |
| `POST` | `/documents/{id}/reprocess` | Retry failed document processing |
| `DELETE` | `/documents/{id}` | Delete a workspace document and its passages |
| `POST` | `/research` | Retrieve cited evidence and optional generated findings |
| `GET` | `/research/history[/{id}]` | List the caller's research history or fetch a saved result |
| `POST`, `GET` | `/reports` | Save a report or list workspace reports |
| `GET` | `/reports/{id}/download?format=markdown\|pdf` | Export a report |
| `GET` | `/admin/audit-logs`, `/admin/analytics` | View workspace audit activity and aggregate metrics (role-gated) |

Uploads use `multipart/form-data` with a `file` field. Research accepts JSON such as `{"question":"What changed in Q2?"}`. The response includes source excerpts and locators; optional generated claims must include matching verbatim source quotes. See the schemas in the live OpenAPI document for complete request and response shapes.
