# Database schema

```mermaid
erDiagram
  USERS ||--o{ ANNOTATIONS : submits
  USERS ||--o{ ADJUDICATIONS : reviews
  USERS ||--o{ EXPERIMENT_RUNS : launches
  USERS ||--o{ AUDIT_EVENTS : acts
  SOURCE_DOCUMENTS ||--o{ SENTENCE_PAIRS : supplies
  SENTENCE_PAIRS ||--o{ ANNOTATIONS : receives
  SENTENCE_PAIRS ||--o| ADJUDICATIONS : gold_label
  SENTENCE_PAIRS ||--o{ PREDICTIONS : scored_as
  SENTENCE_PAIRS ||--o{ EMBEDDINGS : vectorized
  SOURCE_DOCUMENTS ||--o{ EMBEDDINGS : vectorized
  USERS { string id PK string email UK string role string password_hash }
  SOURCE_DOCUMENTS { string id PK string jurisdiction string domain string title string source_url string language string sha256 string license json provenance }
  SENTENCE_PAIRS { string id PK string original string simplified string language string domain string group_key string status string dataset_version }
  ANNOTATIONS { string id PK string pair_id FK string annotator_id FK int score json tags string rationale int confidence }
  ADJUDICATIONS { string pair_id PK_FK float gold_score string reviewer_id FK float disagreement }
  EXPERIMENT_RUNS { string id PK string name string status json config json metrics }
  PREDICTIONS { string id PK string pair_id FK float score string decision json details }
  EMBEDDINGS { string id PK string pair_id FK string source_document_id FK string model_name vector embedding }
  AUDIT_EVENTS { string id PK string actor_id FK string action string object_type json details }
```

The Alembic initial revision is `backend/migrations/versions/0001_initial.py`. It enables `vector` and creates an HNSW cosine index when running on PostgreSQL. Every gold record joins at least two unique annotator rows and an adjudication row. Synthetic fixture status is prohibited from gold adjudication.
