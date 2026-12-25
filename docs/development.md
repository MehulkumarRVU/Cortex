# Development

See the root [README](../README.md) for Docker Compose and Windows PowerShell setup. The API defaults to `sqlite:///./cortex.db` and `./data/uploads`; set `DATABASE_URL` and `UPLOAD_DIR` to change those locations. The API reads embedding settings from `OPENAI_API_KEY`, `EMBEDDING_MODEL`, and `EMBEDDING_API_URL`; the optional finding generator uses `LLM_API_KEY`, `LLM_MODEL`, and `LLM_API_URL`.

SQLite mode is intended for local development and uses synchronous ingestion. Configure Redis/Celery with `TASK_QUEUE_ENABLED=true` for background indexing. `OCR_ENABLED=true` requires Tesseract and `CLAMAV_HOST` enables malware scanning. Docker Compose supplies these services and PostgreSQL/pgvector.

Run focused checks from the project root:

```powershell
.\backend\.venv\Scripts\python.exe -m pytest backend\tests -q
Push-Location frontend
npm run lint
npx tsc --noEmit
npm run build
Pop-Location
```

Backend tests use an isolated in-memory SQLite database and temporary upload directory. The PostgreSQL-specific full-text/vector queries and external scanner, worker, OCR, and model services require integration testing against configured services.
