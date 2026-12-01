"""Constrain adjudicated LMP gold to integer 1–10 values."""
from alembic import op
import sqlalchemy as sa

revision = "0010_integer_adjudication_score"
down_revision = "0009_restore_rating_constraints"
branch_labels = None
depends_on = None


def upgrade():
    checks = sa.inspect(op.get_bind()).get_check_constraints("adjudications")
    if not any("gold_score=cast(gold_scoreasinteger)" in "".join(c.get("sqltext", "").lower().split()) for c in checks):
        with op.batch_alter_table("adjudications") as batch:
            batch.create_check_constraint("ck_adjudications_gold_score_integer", "gold_score = CAST(gold_score AS INTEGER)")


def downgrade():
    checks = sa.inspect(op.get_bind()).get_check_constraints("adjudications")
    if any(c.get("name") == "ck_adjudications_gold_score_integer" for c in checks):
        with op.batch_alter_table("adjudications") as batch:
            batch.drop_constraint("ck_adjudications_gold_score_integer", type_="check")
