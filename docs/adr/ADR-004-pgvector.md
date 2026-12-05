# ADR-004: pgvector in the same PostgreSQL

- **Status:** Accepted
- **Date:** 2026-12-05
- **Decider:** Sadique Ul Hussain (blueprint revision 2.1)

## Context

RAG (6.5) needs a vector store with top-k retrieval and metadata filters. The corpus is two student-written documents, so a few hundred chunks. The assignment names pgvector or a documented alternative, and PostgreSQL is already mandatory.

## Decision

Store chunks and embeddings in a `chunks` table in the same PostgreSQL database using the `pgvector` extension, with an **HNSW index using cosine distance** (`vector_cosine_ops`). Metadata filters (for example `cover_types`) are plain SQL `WHERE` clauses in the same query. The embedding dimension is fixed in the migration only after benchmark B2 confirms the embedding model (ADR-005).

## Alternatives rejected

- Chroma or a separate vector database container: one more service and one more store to back up and keep in sync.
- FAISS in the backend process: no persistence or SQL filtering without extra code.

## Consequences

- Fewer vector features than dedicated stores, none of which ClaimPilot needs.
- Retrieval is transactional, filterable with SQL, and covered by the same backups and grants as the rest of the data.
- The `db` image is `pgvector/pgvector:pg16` instead of plain `postgres:16`.
