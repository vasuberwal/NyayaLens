"""Add 1-5 review dimensions and a stable blind repeat sample."""
from alembic import op
import sqlalchemy as sa

revision = '0006_single_annotator_review'
down_revision = '0005_annotation_dimensions'
branch_labels = None
depends_on = None

def upgrade():
    for table in ('annotations', 'repeat_annotations'):
        existing={c['name'] for c in sa.inspect(op.get_bind()).get_columns(table)}
        if 'meaning_score' not in existing:op.add_column(table, sa.Column('meaning_score', sa.Integer(), nullable=True))
        if 'critical_error' not in existing:op.add_column(table, sa.Column('critical_error', sa.Boolean(), nullable=False, server_default=sa.false()))
        if 'critical_error_categories' not in existing:op.add_column(table, sa.Column('critical_error_categories', sa.JSON(), nullable=False, server_default='[]'))
    bind=op.get_bind();inspector=sa.inspect(bind)
    if 'repeat_selections' not in inspector.get_table_names():
        op.create_table(
            'repeat_selections',
            sa.Column('id', sa.String(36), primary_key=True),
            sa.Column('pair_id', sa.String(36), sa.ForeignKey('sentence_pairs.id', ondelete='CASCADE'), nullable=False),
            sa.Column('annotator_id', sa.String(36), sa.ForeignKey('users.id'), nullable=False),
            sa.Column('selected_at', sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint('annotator_id', 'pair_id', name='uq_repeat_selection_annotator_pair'),
        )
    for name,col in (('ix_repeat_selections_pair_id','pair_id'),('ix_repeat_selections_annotator_id','annotator_id')):
        if name not in {i['name'] for i in sa.inspect(bind).get_indexes('repeat_selections')}:op.create_index(name, 'repeat_selections', [col])

def downgrade():
    op.drop_index('ix_repeat_selections_annotator_id', table_name='repeat_selections')
    op.drop_index('ix_repeat_selections_pair_id', table_name='repeat_selections')
    op.drop_table('repeat_selections')
    for table in ('repeat_annotations', 'annotations'):
        op.drop_column(table, 'critical_error_categories')
        op.drop_column(table, 'critical_error')
        op.drop_column(table, 'meaning_score')
