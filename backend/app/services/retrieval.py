import json
import math
import re
from collections import Counter

from sqlalchemy import func, literal_column, select
from sqlalchemy.orm import Session

from app.models import Chunk, Document

TOKEN_PATTERN = re.compile(r"[a-z0-9][a-z0-9'-]*", re.IGNORECASE)


def _tokens(text: str) -> list[str]:
    return [token.lower() for token in TOKEN_PATTERN.findall(text)]


def _cosine(left: list[float], right: list[float]) -> float:
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if not left_norm or not right_norm:
        return 0.0
    return dot / (left_norm * right_norm)


def _excerpt(text: str, query_terms: list[str]) -> str:
    excerpt = text
    if len(excerpt) > 360:
        matched = set(query_terms).intersection(_tokens(excerpt))
        start = 0
        if matched:
            first_match = min(
                (excerpt.lower().find(term) for term in matched if excerpt.lower().find(term) >= 0),
                default=0,
            )
            start = max(0, first_match - 100)
        excerpt = excerpt[start : start + 360].strip()
        if start:
            excerpt = "…" + excerpt
        if start + 360 < len(text):
            excerpt += "…"
    return excerpt


def _retrieve_postgres(
    db: Session,
    workspace_id: int,
    question: str,
    query_embedding: list[float] | None,
    limit: int,
) -> list[dict]:
    terms = _tokens(question)
    if not terms:
        return []
    text_config = literal_column("'simple'")
    vector_query = func.plainto_tsquery(text_config, question)
    text_vector = func.to_tsvector(text_config, Chunk.content)
    rank = func.ts_rank_cd(text_vector, vector_query)
    lexical_rows = db.execute(
        select(Chunk, Document, rank.label("rank"))
        .join(Document, Chunk.document_id == Document.id)
        .where(
            Chunk.workspace_id == workspace_id,
            Document.workspace_id == workspace_id,
            text_vector.op("@@")(vector_query),
        )
        .order_by(rank.desc())
        .limit(max(limit * 8, 40))
    ).all()
    candidates: dict[int, tuple[Chunk, Document, float, float]] = {}
    if lexical_rows:
        for chunk, document, lexical_score in lexical_rows:
            candidates[chunk.id] = (chunk, document, float(lexical_score), 0.0)
    if query_embedding:
        distance = Chunk.embedding_vector.cosine_distance(query_embedding)
        vector_rows = db.execute(
            select(Chunk, Document, distance.label("distance"))
            .join(Document, Chunk.document_id == Document.id)
            .where(
                Chunk.workspace_id == workspace_id,
                Document.workspace_id == workspace_id,
                Chunk.embedding_vector.is_not(None),
            )
            .order_by(distance)
            .limit(max(limit * 8, 40))
        ).all()
        for chunk, document, distance_value in vector_rows:
            vector_score = max(0.0, 1.0 - float(distance_value))
            existing = candidates.get(chunk.id)
            candidates[chunk.id] = (
                chunk,
                document,
                existing[2] if existing else 0.0,
                vector_score,
            )
    results = []
    for chunk, document, lexical_score, vector_score in candidates.values():
        score = lexical_score + (vector_score * 0.75)
        if score <= 0:
            continue
        results.append(
            {
                "chunk": chunk,
                "document": document,
                "score": round(score, 4),
                "vector_score": round(vector_score, 4),
                "excerpt": _excerpt(chunk.content, terms),
            }
        )
    results.sort(key=lambda result: result["score"], reverse=True)
    return results[:limit]


def _cosine_distance(chunk: Chunk, query_embedding: list[float]) -> float:
    stored = chunk.embedding_vector
    if stored is None:
        return 1.0
    if hasattr(stored, "tolist"):
        stored = stored.tolist()
    return 1.0 - _cosine(query_embedding, stored)


def retrieve(
    db: Session,
    workspace_id: int,
    question: str,
    query_embedding: list[float] | None = None,
    limit: int = 5,
) -> list[dict]:
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        return _retrieve_postgres(db, workspace_id, question, query_embedding, limit)
    rows = db.execute(
        select(Chunk, Document)
        .join(Document, Chunk.document_id == Document.id)
        .where(Chunk.workspace_id == workspace_id, Document.workspace_id == workspace_id)
    ).all()
    query_terms = _tokens(question)
    if not rows or not query_terms:
        return []

    documents = [Counter(_tokens(chunk.content)) for chunk, _ in rows]
    lengths = [sum(counts.values()) for counts in documents]
    average_length = sum(lengths) / max(1, len(lengths))
    frequencies = Counter(
        term
        for term in set(query_terms)
        for counts in documents
        if counts[term] > 0
    )
    scored: list[tuple[float, Chunk, Document, float]] = []
    for (chunk, document), counts, length in zip(rows, documents, lengths):
        lexical = 0.0
        for term in set(query_terms):
            term_frequency = counts[term]
            if not term_frequency:
                continue
            inverse_frequency = math.log(
                1 + (len(rows) - frequencies[term] + 0.5) / (frequencies[term] + 0.5)
            )
            denominator = term_frequency + 1.5 * (
                1 - 0.75 + 0.75 * length / max(average_length, 1)
            )
            lexical += inverse_frequency * term_frequency * 2.5 / denominator
        vector_score = 0.0
        stored_vector = chunk.embedding_vector
        if query_embedding and (stored_vector is not None or chunk.embedding_json):
            stored = stored_vector if stored_vector is not None else json.loads(chunk.embedding_json)
            if hasattr(stored, "tolist"):
                stored = stored.tolist()
            vector_score = max(0.0, _cosine(query_embedding, stored))
        score = lexical + (
            vector_score * 3
            if query_embedding and (stored_vector is not None or chunk.embedding_json)
            else 0
        )
        if score > 0:
            scored.append((score, chunk, document, vector_score))
    scored.sort(key=lambda result: result[0], reverse=True)

    results = []
    for score, chunk, document, vector_score in scored[:limit]:
        excerpt = _excerpt(chunk.content, query_terms)
        results.append(
            {
                "chunk": chunk,
                "document": document,
                "score": round(score, 4),
                "vector_score": round(vector_score, 4),
                "excerpt": excerpt,
            }
        )
    return results
