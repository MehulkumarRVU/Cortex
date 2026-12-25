import json

import httpx

from app.core.config import get_settings

EMBEDDING_BATCH_SIZE = 128


async def embed_texts(texts: list[str]) -> list[list[float]] | None:
    settings = get_settings()
    if not settings.openai_api_key or not texts:
        return None
    embeddings: list[list[float]] = []
    async with httpx.AsyncClient(timeout=45) as client:
        for start in range(0, len(texts), EMBEDDING_BATCH_SIZE):
            batch = texts[start : start + EMBEDDING_BATCH_SIZE]
            response = await client.post(
                settings.embedding_api_url,
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                json={"model": settings.embedding_model, "input": batch},
            )
            response.raise_for_status()
            payload = response.json()
            embeddings.extend(
                item["embedding"]
                for item in sorted(payload["data"], key=lambda item: item["index"])
            )
    return embeddings


def serialize_embedding(embedding: list[float] | None) -> str | None:
    return json.dumps(embedding, separators=(",", ":")) if embedding is not None else None
