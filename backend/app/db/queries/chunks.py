"""Search in the clauses of the policy wording and the claims manual."""

import json

from sqlalchemy import Row, text
from sqlalchemy.orm import Session

# <=> is pgvector's cosine distance. Every clause is compared, so none can be missed
# (ADR-004, amendment 1). Vectors of different models cannot be compared with each other.
CLOSEST = text("""
SELECT clause_id, doc_title, section, title, content, cover_types,
       1 - (embedding <=> CAST(:vector AS vector)) AS similarity
FROM chunks
WHERE embed_model = :embed_model
  AND (CAST(:cover_type AS text) IS NULL OR CAST(:cover_type AS text) = ANY (cover_types))
  AND (CAST(:doc_id AS text) IS NULL OR doc_id = CAST(:doc_id AS text))
ORDER BY similarity DESC, clause_id
LIMIT :size
""")


def closest_clauses(
    session: Session,
    vector: list[float],
    embed_model: str,
    size: int,
    cover_type: str | None = None,
    doc_id: str | None = None,
) -> list[Row]:
    values = {
        "vector": json.dumps(vector),  # "[0.1, 0.2]" is also pgvector's input format
        "embed_model": embed_model,
        "cover_type": cover_type,
        "doc_id": doc_id,
        "size": size,
    }
    return list(session.execute(CLOSEST, values).all())


def clauses_by_id(session: Session, clause_ids: list[str]) -> list[Row]:
    """The clauses with exactly these IDs, without a model. Unknown IDs are left out."""
    return list(
        session.execute(
            text(
                "SELECT clause_id, title, content, cover_types FROM chunks"
                " WHERE clause_id = ANY (:clause_ids) ORDER BY clause_id"
            ),
            {"clause_ids": clause_ids},
        ).all()
    )
