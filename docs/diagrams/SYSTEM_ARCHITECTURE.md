# System architecture

```mermaid
flowchart LR
  Browser[Next.js research workbench] -->|Bearer JWT / JSON| API[FastAPI v1]
  API --> RBAC[Role checks: Admin / Annotator / Researcher]
  API --> ORM[SQLAlchemy]
  ORM --> PG[(PostgreSQL 16 + pgvector)]
  PG --> Prov[Source docs, clauses, pairs, provenance]
  PG --> Labels[Annotations, adjudications, agreement]
  PG --> Runs[Experiment runs, predictions, audit]
  API --> Extract[PyMuPDF text extraction]
  API --> Rules[English and Hindi legal-element rules]
  Rules --> Evidence[Offset-linked evidence spans]
  CLI[ML CLI] --> Data[Gold JSONL + grouped split manifests]
  Data --> TFIDF[TF-IDF baseline]
  Data --> LaBSE[Optional LaBSE baseline]
  Data --> MPNet[Optional multilingual MPNet baseline]
  Data --> XLMR[XLM-R paired regression]
  TFIDF --> Reports[Metrics and challenge reports]
  LaBSE --> Reports
  MPNet --> Reports
  XLMR --> Reports
  Reports --> PG
  Reports --> UI[Experiment charts]
```

PostgreSQL is the configured Compose database and contains source text alongside embeddings. `pgvector` stores 768-dimensional vectors for future similarity retrieval; retrieval is contextual support only. SQLite is only a local adapter for development and tests. The API never treats a rule-based score as a trained model result.
