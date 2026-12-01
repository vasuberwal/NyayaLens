"""Store source URL on each collected pair."""
from alembic import op
import sqlalchemy as sa
revision = "0003_pair_source_url"
down_revision = "0002_collection_slots"
branch_labels = None
depends_on = None

def upgrade():
    columns = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("sentence_pairs")}
    if "source_url" not in columns:
        op.add_column("sentence_pairs", sa.Column("source_url", sa.Text(), nullable=False, server_default=""))

def downgrade():
    op.drop_column("sentence_pairs", "source_url")
