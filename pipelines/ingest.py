"""Load the clauses of the corpus into PostgreSQL with their embeddings (M5.2).

    uv run python -m pipelines ingest-corpus

Only new or changed clauses are embedded, so a second run changes nothing. Ollama is
called before the write transaction opens: when it is not reachable, or one of the
writes fails, the table stays exactly as it was.
"""

import hashlib
import json
import logging
from pathlib import Path

import psycopg

from pipelines.config import IngestConfig
from pipelines.corpus import read_corpus
from pipelines.embedding import embed_clauses
from pipelines.publish import connect

log = logging.getLogger("pipelines")

SELECT_STORED = "SELECT doc_id, clause_id, chunk_no, content_sha256, embed_model FROM chunks"

UPSERT = """
INSERT INTO chunks (doc_id, clause_id, chunk_no, doc_title, section, title, content,
                    cover_types, content_sha256, embed_model, embedding)
VALUES (%(doc_id)s, %(clause_id)s, %(chunk_no)s, %(doc_title)s, %(section)s, %(title)s,
        %(content)s, %(cover_types)s, %(content_sha256)s, %(embed_model)s, %(embedding)s)
ON CONFLICT (doc_id, clause_id, chunk_no) DO UPDATE SET
    doc_title = EXCLUDED.doc_title, section = EXCLUDED.section, title = EXCLUDED.title,
    content = EXCLUDED.content, cover_types = EXCLUDED.cover_types,
    content_sha256 = EXCLUDED.content_sha256, embed_model = EXCLUDED.embed_model,
    embedding = EXCLUDED.embedding, embedded_at = now()
"""

DELETE = "DELETE FROM chunks WHERE (doc_id, clause_id, chunk_no) = (%s, %s, %s)"

Key = tuple[str, str, int]


def chunk_rows(corpus_dir: Path) -> dict[Key, dict]:
    """One row per clause, without its embedding."""
    rows = {}
    for document in read_corpus(corpus_dir):
        for clause in document.clauses:
            row = {
                "doc_id": document.doc_id,
                "clause_id": clause.clause_id,
                "chunk_no": 1,
                "doc_title": document.title,
                "section": clause.section,
                "title": clause.title,
                "content": clause.text,
                "cover_types": list(clause.cover_types),
                "search_text": clause.search_text,
            }
            row["content_sha256"] = hashlib.sha256(json.dumps(row).encode()).hexdigest()
            rows[(document.doc_id, clause.clause_id, 1)] = row
    return rows


def ingest(corpus_dir: Path, config: IngestConfig) -> dict:
    rows = chunk_rows(corpus_dir)
    conn = connect(config.database_url)
    try:
        stored = _stored(conn)
        changed = [
            row
            for key, row in rows.items()
            if stored.get(key) != (row["content_sha256"], config.embed_model)
        ]
        removed = [key for key in stored if key not in rows]
        if changed:
            texts = [row["search_text"] for row in changed]
            vectors = embed_clauses(config.ollama_base_url, config.embed_model, texts)
            for row, vector in zip(changed, vectors, strict=True):
                # json.dumps gives "[0.1, 0.2]", which is also pgvector's input format.
                row.update(embed_model=config.embed_model, embedding=json.dumps(vector))
        with conn.transaction(), conn.cursor() as cur:
            cur.executemany(UPSERT, changed)
            cur.executemany(DELETE, removed)
    finally:
        conn.close()
    summary = {
        "embed_model": config.embed_model,
        "clauses": len(rows),
        "embedded": len(changed),
        "unchanged": len(rows) - len(changed),
        "removed": len(removed),
    }
    log.info("corpus loaded: %s", json.dumps(summary))
    return summary


def _stored(conn: psycopg.Connection) -> dict[Key, tuple[str, str]]:
    with conn.transaction():  # closed again before the slow call to Ollama
        return {(d, c, n): (sha, model) for d, c, n, sha, model in conn.execute(SELECT_STORED)}
