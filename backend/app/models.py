"""Normalized project entities; source text and provenance remain in PostgreSQL."""
from __future__ import annotations
from datetime import datetime, timezone
from sqlalchemy import String, Text, Integer, Float, DateTime, ForeignKey, Boolean, CheckConstraint, UniqueConstraint, Index, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON
from sqlalchemy.types import JSON as JSONType
from pgvector.sqlalchemy import Vector
from .db import Base

def now(): return datetime.now(timezone.utc)
class User(Base):
    __tablename__="users"
    id:Mapped[str]=mapped_column(String(36),primary_key=True)
    email:Mapped[str]=mapped_column(String(320),unique=True,index=True)
    display_name:Mapped[str]=mapped_column(String(200))
    role:Mapped[str]=mapped_column(String(20),index=True)
    password_hash:Mapped[str]=mapped_column(String(300))
    active:Mapped[bool]=mapped_column(Boolean,default=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class SourceDocument(Base):
    __tablename__="source_documents"
    id:Mapped[str]=mapped_column(String(36),primary_key=True)
    jurisdiction:Mapped[str]=mapped_column(String(200),default="India")
    domain:Mapped[str]=mapped_column(String(100),index=True)
    title:Mapped[str]=mapped_column(String(500))
    source_url:Mapped[str]=mapped_column(Text,default="")
    publisher:Mapped[str|None]=mapped_column(String(300))
    language:Mapped[str]=mapped_column(String(20))
    publication_date:Mapped[str|None]=mapped_column(String(20))
    effective_date:Mapped[str|None]=mapped_column(String(20))
    license:Mapped[str]=mapped_column(String(500),default="unknown; verify before reuse")
    sha256:Mapped[str|None]=mapped_column(String(64),index=True)
    storage_key:Mapped[str|None]=mapped_column(Text)
    extracted_text:Mapped[str|None]=mapped_column(Text)
    provenance:Mapped[dict]=mapped_column(JSON,default=dict)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class SentencePair(Base):
    __tablename__="sentence_pairs"
    __table_args__=(CheckConstraint("language IN ('English','Hindi')"),CheckConstraint("status IN ('candidate','human_annotated','adjudicated','synthetic_fixture','llm_assisted_candidate')"),Index("ix_pairs_group_domain","group_key","domain"))
    id:Mapped[str]=mapped_column(String(36),primary_key=True)
    original:Mapped[str]=mapped_column(Text)
    simplified:Mapped[str]=mapped_column(Text)
    source_url:Mapped[str]=mapped_column(Text,default="")
    language:Mapped[str]=mapped_column(String(20),index=True)
    domain:Mapped[str]=mapped_column(String(100),index=True)
    context_before:Mapped[str]=mapped_column(Text,default="")
    context_after:Mapped[str]=mapped_column(Text,default="")
    source_document_id:Mapped[str|None]=mapped_column(ForeignKey("source_documents.id",ondelete="SET NULL"),index=True)
    provenance:Mapped[str]=mapped_column(String(100))
    status:Mapped[str]=mapped_column(String(32),default="candidate",index=True)
    group_key:Mapped[str]=mapped_column(String(300),index=True)
    dataset_version:Mapped[str]=mapped_column(String(100),default="unversioned")
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    annotations:Mapped[list["Annotation"]]=relationship(back_populates="pair",cascade="all, delete-orphan")
    source_document:Mapped[SourceDocument|None]=relationship()

class CollectionSlot(Base):
    __tablename__="collection_slots"
    id:Mapped[str]=mapped_column(String(36),primary_key=True)
    slot_number:Mapped[int]=mapped_column(Integer,unique=True,index=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class Annotation(Base):
    __tablename__="annotations"
    __table_args__=(CheckConstraint("score BETWEEN 1 AND 10",name="ck_annotations_score_range"),CheckConstraint("meaning_score IS NULL OR meaning_score BETWEEN 1 AND 10",name="ck_annotations_meaning_score_range"),CheckConstraint("readability_score IS NULL OR readability_score BETWEEN 1 AND 5",name="ck_annotations_readability_score_range"),CheckConstraint("legal_accuracy_score IS NULL OR legal_accuracy_score BETWEEN 1 AND 5",name="ck_annotations_legal_accuracy_score_range"),CheckConstraint("score_scale IN ('LEGACY_1_5','LEGACY_UNKNOWN','LMP_1_10')",name="ck_annotations_score_scale"),CheckConstraint("confidence BETWEEN 1 AND 5",name="ck_annotations_confidence_range"),UniqueConstraint("pair_id","annotator_id",name="uq_pair_annotator"))
    id:Mapped[str]=mapped_column(String(36),primary_key=True)
    pair_id:Mapped[str]=mapped_column(ForeignKey("sentence_pairs.id",ondelete="CASCADE"),index=True)
    annotator_id:Mapped[str]=mapped_column(ForeignKey("users.id"),index=True)
    score:Mapped[int]=mapped_column(Integer)
    meaning_score:Mapped[int|None]=mapped_column(Integer)
    score_scale:Mapped[str]=mapped_column(String(16),default="LMP_1_10",server_default=text("'LEGACY_UNKNOWN'"))
    readability_score:Mapped[int|None]=mapped_column(Integer)
    legal_accuracy_score:Mapped[int|None]=mapped_column(Integer)
    critical_error:Mapped[bool]=mapped_column(Boolean,default=False)
    critical_error_categories:Mapped[list]=mapped_column(JSON,default=list)
    tags:Mapped[list]=mapped_column(JSON,default=list)
    rationale:Mapped[str]=mapped_column(Text)
    note:Mapped[str]=mapped_column(Text,default="")
    confidence:Mapped[int]=mapped_column(Integer)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    pair:Mapped[SentencePair]=relationship(back_populates="annotations")

class RepeatAnnotation(Base):
    __tablename__="repeat_annotations"
    __table_args__=(CheckConstraint("score BETWEEN 1 AND 10",name="ck_repeat_annotations_score_range"),CheckConstraint("meaning_score IS NULL OR meaning_score BETWEEN 1 AND 10",name="ck_repeat_annotations_meaning_score_range"),CheckConstraint("readability_score IS NULL OR readability_score BETWEEN 1 AND 5",name="ck_repeat_annotations_readability_score_range"),CheckConstraint("legal_accuracy_score IS NULL OR legal_accuracy_score BETWEEN 1 AND 5",name="ck_repeat_annotations_legal_accuracy_score_range"),CheckConstraint("score_scale IN ('LEGACY_1_5','LEGACY_UNKNOWN','LMP_1_10')",name="ck_repeat_annotations_score_scale"),UniqueConstraint("pair_id","annotator_id",name="uq_repeat_pair_annotator"))
    id:Mapped[str]=mapped_column(String(36),primary_key=True)
    pair_id:Mapped[str]=mapped_column(ForeignKey("sentence_pairs.id",ondelete="CASCADE"),index=True)
    annotator_id:Mapped[str]=mapped_column(ForeignKey("users.id"),index=True)
    score:Mapped[int]=mapped_column(Integer)
    meaning_score:Mapped[int|None]=mapped_column(Integer)
    score_scale:Mapped[str]=mapped_column(String(16),default="LMP_1_10",server_default=text("'LEGACY_UNKNOWN'"))
    readability_score:Mapped[int|None]=mapped_column(Integer)
    legal_accuracy_score:Mapped[int|None]=mapped_column(Integer)
    critical_error:Mapped[bool]=mapped_column(Boolean,default=False)
    critical_error_categories:Mapped[list]=mapped_column(JSON,default=list)
    tags:Mapped[list]=mapped_column(JSON,default=list)
    rationale:Mapped[str]=mapped_column(Text)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class RepeatSelection(Base):
    __tablename__="repeat_selections"
    __table_args__=(UniqueConstraint("annotator_id","pair_id",name="uq_repeat_selection_annotator_pair"),)
    id:Mapped[str]=mapped_column(String(36),primary_key=True)
    pair_id:Mapped[str]=mapped_column(ForeignKey("sentence_pairs.id",ondelete="CASCADE"),index=True)
    annotator_id:Mapped[str]=mapped_column(ForeignKey("users.id"),index=True)
    selected_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class Adjudication(Base):
    __tablename__="adjudications"
    __table_args__=(CheckConstraint("gold_score BETWEEN 1 AND 10",name="ck_adjudications_gold_score_range"),CheckConstraint("gold_score = CAST(gold_score AS INTEGER)",name="ck_adjudications_gold_score_integer"),CheckConstraint("score_scale = 'LMP_1_10'",name="ck_adjudications_score_scale"),CheckConstraint("disagreement >= 0",name="ck_adjudications_disagreement_nonnegative"))
    pair_id:Mapped[str]=mapped_column(ForeignKey("sentence_pairs.id",ondelete="CASCADE"),primary_key=True)
    gold_score:Mapped[float]=mapped_column(Float)
    score_scale:Mapped[str]=mapped_column(String(16),default="LMP_1_10",server_default=text("'LMP_1_10'"))
    reviewer_id:Mapped[str]=mapped_column(ForeignKey("users.id"))
    disagreement:Mapped[float]=mapped_column(Float)
    rationale:Mapped[str]=mapped_column(Text,default="")
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class ExperimentRun(Base):
    __tablename__="experiment_runs"
    id:Mapped[str]=mapped_column(String(36),primary_key=True)
    name:Mapped[str]=mapped_column(String(100),index=True)
    config:Mapped[dict]=mapped_column(JSON,default=dict)
    dataset_version:Mapped[str|None]=mapped_column(String(100))
    status:Mapped[str]=mapped_column(String(30),default="pending",index=True)
    metrics:Mapped[dict|None]=mapped_column(JSON)
    error:Mapped[str|None]=mapped_column(Text)
    created_by:Mapped[str]=mapped_column(ForeignKey("users.id"))
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    started_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    finished_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True))

class Prediction(Base):
    __tablename__="predictions"
    id:Mapped[str]=mapped_column(String(36),primary_key=True)
    pair_id:Mapped[str|None]=mapped_column(ForeignKey("sentence_pairs.id"),index=True)
    # Nullable for analyses where a preservation score cannot be responsibly assessed.
    score:Mapped[float|None]=mapped_column(Float,nullable=True)
    decision:Mapped[str]=mapped_column(String(40))
    details:Mapped[dict]=mapped_column(JSON,default=dict)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class AuditEvent(Base):
    __tablename__="audit_events"
    id:Mapped[str]=mapped_column(String(36),primary_key=True)
    actor_id:Mapped[str|None]=mapped_column(ForeignKey("users.id"),index=True)
    action:Mapped[str]=mapped_column(String(100),index=True)
    object_type:Mapped[str]=mapped_column(String(100))
    object_id:Mapped[str|None]=mapped_column(String(100))
    details:Mapped[dict]=mapped_column(JSON,default=dict)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class Embedding(Base):
    __tablename__="embeddings"
    __table_args__=(CheckConstraint("(pair_id IS NULL) != (source_document_id IS NULL)"),)
    id:Mapped[str]=mapped_column(String(36),primary_key=True)
    pair_id:Mapped[str|None]=mapped_column(ForeignKey("sentence_pairs.id",ondelete="CASCADE"),index=True)
    source_document_id:Mapped[str|None]=mapped_column(ForeignKey("source_documents.id",ondelete="CASCADE"),index=True)
    model_name:Mapped[str]=mapped_column(String(300))
    model_version:Mapped[str]=mapped_column(String(100))
    embedding:Mapped[list]=mapped_column(Vector(768).with_variant(JSONType(),"sqlite"))
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
