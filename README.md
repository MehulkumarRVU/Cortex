# Cortex

Cortex is a private, evidence-first knowledge workspace. Upload documents, collaborate in role-scoped workspaces, search indexed passages, and save cited research as downloadable reports. The responsive interface includes a softly animated 3D knowledge orb, page transitions, and reduced-motion support.

## Run locally with Docker

1. Copy `.env.example` to `.env`.
2. Set `SECRET_KEY` to a unique random value of at least 40 characters and set `POSTGRES_PASSWORD` to a unique URL-safe password. The example values are placeholders, not secure defaults.
3. From the project root, run:

   ```powershell
   docker compose up --build
   ```

4. Open [http://localhost:3000](http://localhost:3000). The API health check is at [http://localhost:8000/health](http://localhost:8000/health); interactive API docs are at [http://localhost:8000/docs](http://localhost:8000/docs).

Compose starts the frontend, FastAPI API, PostgreSQL with pgvector, Redis/Celery worker, ClamAV, and Tesseract OCR. PostgreSQL, Redis, and uploaded files persist in Docker volumes. First startup may take a few minutes while the malware scanner initializes.

## Run without Docker

Use the SQLite development configuration and install backend dependencies:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

In another PowerShell window:

```powershell
cd frontend
npm ci
npm run dev
```

The browser app expects the API at `http://localhost:8000/api` by default. To use a different address, set `NEXT_PUBLIC_API_BASE_URL` before building the frontend. The SQLite configuration processes uploads synchronously; OCR, antivirus scanning, and background processing require the corresponding services and configuration.

## Capabilities

- Account registration/login, Argon2id password hashing, short-lived access tokens, rotating refresh tokens, logout, and password changes.
- Workspace isolation, invitations, owner/admin/member/viewer roles, membership management, and role-checked API operations.
- PDF, DOCX, XLSX, CSV, TXT, and Markdown ingestion with source locators, duplicate detection, validation, and retryable processing.
- Optional OCR, ClamAV scanning, Celery/Redis background indexing, and OpenAI-compatible embeddings.
- Hybrid retrieval: BM25-style lexical ranking in SQLite; PostgreSQL full-text ranking with pgvector cosine search when embeddings are configured.
- Evidence-first research with source citations and optional generated findings filtered against verbatim source quotes. Exact-quote checks do not prove that every paraphrase is entailed.
- Per-user research history, workspace audit events and analytics, saved reports, Markdown/PDF exports, and original-source downloads.
- Responsive dashboard, research and library views, administration screens, animated transitions, and reduced-motion support.

## Configuration and operational limitations

`.env.example` documents the supported environment variables. Provider API keys are optional; without them Cortex returns retrieved evidence rather than generated conclusions. Invitations are created as private shareable links; an email-delivery service is not configured. Local SQLite mode uses in-memory rate limiting and synchronous processing, and is intended for trusted development.

The Compose stack is a deployable local foundation, not a fully operated production service. Before public or sensitive-data deployment, configure production secrets, TLS and restrictive CORS, backups/retention, monitoring, external-service policies, and operational incident procedures. Validate the selected PostgreSQL, OCR, antivirus, queue, and model-provider configuration in the actual deployment environment.

## Tests

```powershell
.\backend\.venv\Scripts\python.exe -m pytest backend\tests -q
Push-Location frontend
npm run lint
npx tsc --noEmit
npm run build
Pop-Location
```

See [architecture](docs/architecture.md), [API](docs/api.md), [security](docs/security.md), and [development](docs/development.md) for details.
