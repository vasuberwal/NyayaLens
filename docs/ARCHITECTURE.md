# Architecture

NyayaLens separates the authenticated Next.js client (`frontend/`), FastAPI v1 service (`backend/`), research pipelines (`ml/`), source/data schemas (`data/`), and research documentation (`docs/`). SQLAlchemy models map source documents, bilingual sentence pairs, users, independent ratings, adjudications, experiment runs, predictions, audit events and vector embeddings. PostgreSQL 16 is configured in Docker Compose; Alembic enables the pgvector and pgcrypto extensions, creates the relational schema and adds a cosine HNSW index for 768-dimensional embeddings. SQLAlchemy also supports SQLite for isolated tests/local development.

The API validates bearer tokens and resolves active users/roles from the database. Passwords use scrypt hashes. Annotator, researcher and admin roles have explicit route access. Uploads are limited to text/PDF with a size/content check; PDF extraction is review-required. The application stores extracted text and source metadata in PostgreSQL. It does not call external LLMs or send documents to third parties.

The compare view currently uses deterministic bilingual evidence rules and labels their output as heuristic. A separate XLM-R cross-encoder pipeline can train on adjudicated gold and report held-out metrics when data/checkpoints exist. TF-IDF, LaBSE and multilingual MPNet are comparison baselines. Embeddings and predictions do not replace relational provenance or human adjudication.

Docker, the database migration and API routes have not been runtime-verified in this environment. See [build status](../BUILD_STATUS.md) for checks actually performed and remaining environment constraints.
