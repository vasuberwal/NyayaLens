"""Retain legacy score bounds after SQLite batch schema rewrite."""
from alembic import op
import sqlalchemy as sa

revision = "0009_restore_rating_constraints"
down_revision = "0008_explicit_lmp_1_to_10_scale"
branch_labels = None
depends_on = None


def upgrade():
    # 0008's SQLite table recreation reflected the earlier anonymous CHECK
    # constraints without names. Add named equivalents so database-level
    # validation remains explicit and stable on both SQLite and PostgreSQL.
    with op.batch_alter_table("annotations") as batch:
        batch.create_check_constraint("ck_annotations_score_range", "score BETWEEN 1 AND 10")
        batch.create_check_constraint("ck_annotations_confidence_range", "confidence BETWEEN 1 AND 5")
    with op.batch_alter_table("repeat_annotations") as batch:
        batch.create_check_constraint("ck_repeat_annotations_score_range", "score BETWEEN 1 AND 10")
    with op.batch_alter_table("adjudications") as batch:
        batch.create_check_constraint("ck_adjudications_gold_score_range", "gold_score BETWEEN 1 AND 10")
        if "ck_adjudications_gold_score_integer" not in {c.get("name") for c in sa.inspect(op.get_bind()).get_check_constraints("adjudications")}:
            batch.create_check_constraint("ck_adjudications_gold_score_integer", "gold_score = CAST(gold_score AS INTEGER)")
        batch.create_check_constraint("ck_adjudications_disagreement_nonnegative", "disagreement >= 0")


def downgrade():
    for table, names in (
        ("adjudications", ("ck_adjudications_disagreement_nonnegative", "ck_adjudications_gold_score_integer", "ck_adjudications_gold_score_range")),
        ("repeat_annotations", ("ck_repeat_annotations_score_range",)),
        ("annotations", ("ck_annotations_confidence_range", "ck_annotations_score_range")),
    ):
        with op.batch_alter_table(table) as batch:
            for name in names:
                batch.drop_constraint(name, type_="check")
