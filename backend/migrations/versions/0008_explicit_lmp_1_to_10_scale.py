"""Make annotation score scale explicit; preserve historical rating values."""
from alembic import op
import sqlalchemy as sa

revision = "0008_explicit_lmp_1_to_10_scale"
down_revision = "0007_nullable_unassessed_prediction_score"
branch_labels = None
depends_on = None


def _norm(value):
    return "".join(str(value).lower().split()).replace('"', "")


def _has_check(table, expression):
    target = _norm(expression).strip("()")
    return any(_norm(row.get("sqltext", "")).strip("()") == target
               for row in sa.inspect(op.get_bind()).get_check_constraints(table))


def upgrade():
    for table in ("annotations", "repeat_annotations"):
        columns = {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}
        if "score_scale" not in columns:
            op.add_column(table, sa.Column("score_scale", sa.String(16), nullable=True))
            op.execute(sa.text(
                f"UPDATE {table} SET score_scale = CASE "
                "WHEN meaning_score BETWEEN 1 AND 5 AND score BETWEEN 1 AND 5 "
                "THEN 'LEGACY_1_5' ELSE 'LEGACY_UNKNOWN' END"
            ))
            with op.batch_alter_table(table) as batch:
                batch.alter_column("score_scale", existing_type=sa.String(16), nullable=False,
                                   server_default=sa.text("'LEGACY_UNKNOWN'"))
        checks = (
            (f"ck_{table}_score_scale", "score_scale IN ('LEGACY_1_5','LEGACY_UNKNOWN','LMP_1_10')"),
            (f"ck_{table}_meaning_score_lmp_1_10", "meaning_score IS NULL OR meaning_score BETWEEN 1 AND 10"),
            (f"ck_{table}_readability_score_1_5", "readability_score IS NULL OR readability_score BETWEEN 1 AND 5"),
            (f"ck_{table}_legal_accuracy_score_1_5", "legal_accuracy_score IS NULL OR legal_accuracy_score BETWEEN 1 AND 5"),
        )
        for name, expression in checks:
            if not _has_check(table, expression):
                with op.batch_alter_table(table) as batch:
                    batch.create_check_constraint(name, expression)

    columns = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("adjudications")}
    if "score_scale" not in columns:
        op.add_column("adjudications", sa.Column("score_scale", sa.String(16), nullable=True))
        op.execute(sa.text("UPDATE adjudications SET score_scale = 'LMP_1_10'"))
        with op.batch_alter_table("adjudications") as batch:
            batch.alter_column("score_scale", existing_type=sa.String(16), nullable=False,
                               server_default=sa.text("'LMP_1_10'"))
    if not _has_check("adjudications", "score_scale = 'LMP_1_10'"):
        with op.batch_alter_table("adjudications") as batch:
            batch.create_check_constraint("ck_adjudications_score_scale", "score_scale = 'LMP_1_10'")


def downgrade():
    bind = op.get_bind()
    new_labels = 0
    for table in ("annotations", "repeat_annotations"):
        new_labels += bind.execute(sa.text(
            f"SELECT COUNT(*) FROM {table} WHERE score_scale = 'LMP_1_10'"
        )).scalar_one()
    if new_labels:
        raise RuntimeError("Cannot remove score-scale provenance after LMP_1_10 ratings exist.")
    with op.batch_alter_table("adjudications") as batch:
        batch.drop_constraint("ck_adjudications_score_scale", type_="check")
        batch.drop_column("score_scale")
    for table in ("repeat_annotations", "annotations"):
        with op.batch_alter_table(table) as batch:
            for name in (f"ck_{table}_legal_accuracy_score_1_5", f"ck_{table}_readability_score_1_5", f"ck_{table}_meaning_score_lmp_1_10", f"ck_{table}_score_scale"):
                if name in {row.get("name") for row in sa.inspect(op.get_bind()).get_check_constraints(table)}:
                    batch.drop_constraint(name, type_="check")
            batch.drop_column("score_scale")
