# Architecture

Cortex is a Next.js client backed by a FastAPI service. SQLAlchemy persists accounts, workspaces, document metadata and passages, rotating refresh-token records, invitations, audit events, research history, and reports. The local development default is SQLite; Docker Compose uses PostgreSQL with pgvector, Redis/Celery, ClamAV, and a shared uploads volume.

## Document lifecycle

`POST /api/documents/upload` validates allowed types and size, scans for malware when ClamAV is configured, hashes bytes for workspace-local duplicate detection, and stores the original under a server-generated name. PDF, DOCX, XLSX, CSV, TXT, and Markdown text is extracted with source locators, split into overlapping passages, and indexed. OCR can extract image-only PDF text when enabled. With the queue enabled, ingestion is delegated to Celery; failed documents can be retried.

SQLite development mode uses synchronous indexing and BM25-style lexical ranking. PostgreSQL uses a GIN full-text index and, when vectors are configured, an HNSW pgvector cosine index. Queries and source downloads are scoped to the authenticated workspace. Optional OpenAI-compatible endpoints provide embeddings and generated findings.

## Research and reports

Research retrieves source passages and returns citation metadata and excerpts. An optional generation path accepts only findings that include a verbatim quote present in one of the retrieved passages. This check is a useful grounding filter, not a proof of semantic entailment or answer correctness. Research sessions belong to their author; saved reports and audit/analytics data are workspace-scoped. Reports can be downloaded as Markdown or PDF.

## Runtime shape

- Frontend: Next.js, TypeScript, React, Framer Motion, Lucide icons.
- API: FastAPI, SQLAlchemy, Pydantic Settings, Argon2id, signed access tokens and one-time rotating refresh tokens.
- Data: SQLite for local development; PostgreSQL and pgvector in Compose.
- Jobs/services: Celery with Redis, optional ClamAV, optional Tesseract OCR.
- Extraction: pypdf, python-docx, openpyxl, Python CSV/text support.
- Model integrations: configurable OpenAI-compatible embeddings and chat-completions endpoints.

The API applies the initial schema migration during startup. Production operations still require deployment-specific backups, monitoring, TLS, secret management, and service validation.
