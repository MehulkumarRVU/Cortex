from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy import Column, JSON, Text, inspect, text

from app import models  # noqa: F401
from app.db import Base

revision = "0001_workspace_research_platform"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        bind.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS vector")
    Base.metadata.create_all(bind=bind, checkfirst=True)
    columns = {column["name"] for column in inspect(bind).get_columns("documents")}
    if "error_message" not in columns:
        op.add_column("documents", Column("error_message", Text(), nullable=True))
    chunk_columns = {column["name"] for column in inspect(bind).get_columns("chunks")}
    if "embedding_vector" not in chunk_columns:
        op.add_column(
            "chunks",
            Column(
                "embedding_vector",
                Vector(1536).with_variant(JSON(), "sqlite"),
                nullable=True,
            ),
        )
    if bind.dialect.name == "postgresql":
        indexes = {index["name"] for index in inspect(bind).get_indexes("chunks")}
        if "ix_chunks_content_fts" not in indexes:
            op.execute(
                "CREATE INDEX ix_chunks_content_fts "
                "ON chunks USING gin (to_tsvector('simple', content))"
            )
        if "ix_chunks_embedding_vector_hnsw" not in indexes:
            op.create_index(
                "ix_chunks_embedding_vector_hnsw",
                "chunks",
                ["embedding_vector"],
                postgresql_using="hnsw",
                postgresql_ops={"embedding_vector": "vector_cosine_ops"},
            )
    bind.execute(
        text("UPDATE documents SET status = 'indexed' WHERE status IS NULL")
    )


def downgrade() -> None:
    raise RuntimeError(
        "This initial data-preserving migration cannot be downgraded automatically."
    )
