"""Capture human readability and legal accuracy ratings separately."""
from alembic import op
import sqlalchemy as sa
revision='0005_annotation_dimensions';down_revision='0004_repeat_ratings';branch_labels=None;depends_on=None
def upgrade():
 for table in ('annotations','repeat_annotations'):
  existing={c['name'] for c in sa.inspect(op.get_bind()).get_columns(table)}
  if 'readability_score' not in existing:op.add_column(table,sa.Column('readability_score',sa.Integer(),nullable=True))
  if 'legal_accuracy_score' not in existing:op.add_column(table,sa.Column('legal_accuracy_score',sa.Integer(),nullable=True))
def downgrade():
 for table in ('repeat_annotations','annotations'):
  op.drop_column(table,'legal_accuracy_score');op.drop_column(table,'readability_score')
