"""Allow analysis records without an unsupported preservation score."""
from alembic import op
import sqlalchemy as sa

revision = "0007_nullable_unassessed_prediction_score"
down_revision = "0006_single_annotator_review"
branch_labels = None
depends_on = None


def upgrade():
    score = next(c for c in sa.inspect(op.get_bind()).get_columns("predictions") if c["name"] == "score")
    if not score["nullable"]:
        with op.batch_alter_table("predictions") as batch:
            batch.alter_column("score", existing_type=sa.Float(), nullable=True)


def downgrade():
    bind = op.get_bind()
    null_scores = bind.execute(sa.text("SELECT COUNT(*) FROM predictions WHERE score IS NULL")).scalar_one()
    if null_scores:
        raise RuntimeError("Cannot restore NOT NULL while unscored analysis records exist.")
    with op.batch_alter_table("predictions") as batch:
        batch.alter_column("score", existing_type=sa.Float(), nullable=False)
