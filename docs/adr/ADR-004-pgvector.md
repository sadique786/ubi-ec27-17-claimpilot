# ADR-004: pgvector in the same PostgreSQL

- **Status:** Accepted; the index and the retrieval details changed on 2026-12-26 (amendment 1)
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

## Amendment 1 (2026-12-26, M5.2): exact search, one row per clause

Approved by Sadique Ul Hussain with the Milestone 5 design. **Point 1 changes blueprint revision 2.1.** Migration: `backend/migrations/versions/0004_m5_chunks.py`.

1. **No HNSW index.** The corpus has 78 clauses, not a few hundred chunks. PostgreSQL compares a question with every clause, which always finds the true closest ones. HNSW is an approximate index: it can miss a clause, and its speed only matters for far larger tables. Measured in Claude's workspace on the 40 tuning questions: 0.8 ms median and 4.3 ms at most per search. Add an index only if the corpus grows to many thousand rows.
2. **One row is one clause.** A clause with its titles is 124 to 825 characters long, so none has to be split, and a citation always names exactly the text the model has read. `chunk_no` stays in the key and is always 1.
3. **The vector length is 768**, from the model chosen in ADR-005 (amendment 3). A model with another length needs a migration; the loading job then fails and changes nothing.
4. **Two columns decide what is embedded again:** `content_sha256` and `embed_model`. A second run with the same corpus and model does not call Ollama and changes no row.
5. **A separate one-shot job loads the table** (`corpus` in `infra/compose.yaml`). Claims still load when Ollama is not running.
