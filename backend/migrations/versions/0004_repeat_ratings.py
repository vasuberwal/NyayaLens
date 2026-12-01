"""Blind repeat ratings for single-annotator consistency."""
from alembic import op
import sqlalchemy as sa
revision='0004_repeat_ratings';down_revision='0003_pair_source_url';branch_labels=None;depends_on=None
def upgrade():
 bind=op.get_bind();inspector=sa.inspect(bind)
 if 'repeat_annotations' not in inspector.get_table_names():
  op.create_table('repeat_annotations',sa.Column('id',sa.String(36),primary_key=True),sa.Column('pair_id',sa.String(36),sa.ForeignKey('sentence_pairs.id',ondelete='CASCADE'),nullable=False),sa.Column('annotator_id',sa.String(36),sa.ForeignKey('users.id'),nullable=False),sa.Column('score',sa.Integer,nullable=False),sa.Column('tags',sa.JSON,nullable=False),sa.Column('rationale',sa.Text,nullable=False),sa.Column('created_at',sa.DateTime(timezone=True),nullable=False),sa.CheckConstraint('score BETWEEN 1 AND 10'),sa.UniqueConstraint('pair_id','annotator_id',name='uq_repeat_pair_annotator'))
 for name,col in (('ix_repeat_annotations_pair_id','pair_id'),('ix_repeat_annotations_annotator_id','annotator_id')):
  if name not in {i['name'] for i in sa.inspect(bind).get_indexes('repeat_annotations')}:op.create_index(name,'repeat_annotations',[col])
def downgrade():
 op.drop_table('repeat_annotations')
