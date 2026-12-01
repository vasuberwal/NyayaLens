"""Create 300 unlabelled collection slots."""
from alembic import op
import sqlalchemy as sa
import uuid
revision = "0002_collection_slots"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "collection_slots" not in inspector.get_table_names():
      op.create_table(
        "collection_slots",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("slot_number", sa.Integer(), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
      )
    inspector = sa.inspect(bind)
    if "ix_collection_slots_slot_number" not in {i["name"] for i in inspector.get_indexes("collection_slots")}:
      op.create_index("ix_collection_slots_slot_number", "collection_slots", ["slot_number"], unique=True)
    slots = sa.table("collection_slots", sa.column("id", sa.String), sa.column("slot_number", sa.Integer), sa.column("created_at", sa.DateTime(timezone=True)))
    from datetime import datetime, timezone
    existing = {r[0] for r in bind.execute(sa.text("SELECT slot_number FROM collection_slots"))}
    op.bulk_insert(slots, [{"id": str(uuid.uuid4()), "slot_number": i, "created_at": datetime.now(timezone.utc)} for i in range(1, 301) if i not in existing])

def downgrade():
    op.drop_index("ix_collection_slots_slot_number", table_name="collection_slots")
    op.drop_table("collection_slots")
