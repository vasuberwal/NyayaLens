"""Initial normalized schema."""
from alembic import op
from app.db import Base
from app import models
revision="0001_initial";down_revision=None;branch_labels=None;depends_on=None
def upgrade():
    bind=op.get_bind()
    if bind.dialect.name=="postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
        op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    Base.metadata.create_all(bind=bind)
    if bind.dialect.name=="postgresql":
        op.execute("CREATE INDEX IF NOT EXISTS ix_embeddings_hnsw ON embeddings USING hnsw (embedding vector_cosine_ops)")
def downgrade(): Base.metadata.drop_all(bind=op.get_bind())
