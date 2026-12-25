import asyncio
from pathlib import Path

import httpx
from sqlalchemy import select

from app.db import SessionLocal
from app.models import Chunk, Document
from app.services.embeddings import embed_texts, serialize_embedding
from app.services.extraction import extract_sections, make_chunks
from workers.celery_app import celery_app


@celery_app.task(bind=True, max_retries=3, name="documents.process")
def process_document(self, document_id: int) -> None:
    with SessionLocal() as db:
        document = db.scalar(
            select(Document).where(
                Document.id == document_id,
                Document.status.in_(("queued", "failed", "processing")),
            )
        )
        if document is None:
            return
        document.status = "processing"
        document.error_message = None
        db.commit()
        try:
            content = Path(document.file_path).read_bytes()
            sections = extract_sections(document.filename, content)
            chunks = make_chunks(sections)
            if not chunks:
                raise ValueError("No readable text was found in the document.")
            vectors = asyncio.run(embed_texts([text for _, text in chunks]))
            document.chunks = [
                Chunk(
                    workspace_id=document.workspace_id,
                    locator=locator[:160],
                    content=text,
                    embedding_json=serialize_embedding(vectors[index]) if vectors else None,
                    embedding_vector=vectors[index] if vectors else None,
                )
                for index, (locator, text) in enumerate(chunks)
            ]
            document.chunk_count = len(chunks)
            document.status = "indexed"
            db.commit()
        except (httpx.HTTPError, OSError, ValueError) as error:
            db.rollback()
            document = db.get(Document, document_id)
            if document is None:
                return
            document.error_message = str(error)[:1000]
            if self.request.retries < self.max_retries and isinstance(
                error, (httpx.HTTPError, OSError)
            ):
                document.status = "queued"
                db.commit()
                raise self.retry(exc=error, countdown=2**self.request.retries) from error
            document.status = "failed"
            db.commit()
            raise
