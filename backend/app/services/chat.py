"""Answer one question about the policy wording or the claims manual.

Connects the parts that must not know each other: the question is embedded as the clauses
were (pipelines), searched in PostgreSQL (backend) and answered by the model (ai/rag).
"""

import logging
import time

from sqlalchemy.orm import Session

from ai.ollama import OllamaError
from ai.rag.answer import Answer, UnusableReply, answer_question
from ai.rag.prompt import Chunk
from backend.app.db.queries.chunks import closest_clauses
from backend.app.errors import RequestProblem
from backend.app.settings import Settings
from pipelines.embedding import EmbeddingError, embed_question

log = logging.getLogger("backend.chat")

CLAUSES = 8  # ADR-005, amendment 3
TIME_LIMIT_S = 180  # nginx waits a little longer (frontend/nginx.conf)

NOT_LOADED = "Document search is not ready: the clauses have not been loaded"
NO_MODEL = "The language model does not answer. Check that Ollama is running and has its models"
TOO_SLOW = f"The answer took longer than {TIME_LIMIT_S} seconds. Try again"
NOT_USABLE = "The language model gave no usable answer. Try again"


def ask(
    session: Session,
    settings: Settings,
    question: str,
    cover_type: str | None = None,
    doc_id: str | None = None,
) -> Answer:
    started = time.monotonic()
    deadline = started + TIME_LIMIT_S

    def search(text: str) -> list[Chunk]:
        # Each commit gives the database connection back before a slow call to Ollama, so
        # waiting answers cannot use up the connections that the queue needs.
        session.commit()
        vector = embed_question(
            settings.ollama_base_url, settings.embed_model, text, timeout=TIME_LIMIT_S
        )
        rows = closest_clauses(session, vector, settings.embed_model, CLAUSES, cover_type, doc_id)
        session.commit()
        if not rows:
            raise RequestProblem(503, NOT_LOADED, [])
        return [
            Chunk(
                clause_id=row.clause_id,
                document=row.doc_title,
                section=row.section,
                title=row.title,
                text=row.content,
                cover_types=tuple(row.cover_types),
                similarity=row.similarity,
            )
            for row in rows
        ]

    try:
        answer = answer_question(
            question,
            search,
            base_url=settings.ollama_base_url,
            model=settings.llm_model,
            deadline=deadline,
            cover_type=cover_type,
        )
    except (OllamaError, EmbeddingError, UnusableReply) as error:
        log.error("no answer from the model", extra={"fields": {"reason": str(error)}})
        if isinstance(error, UnusableReply):
            message = NOT_USABLE
        elif time.monotonic() >= deadline:
            message = TOO_SLOW
        else:
            message = NO_MODEL
        raise RequestProblem(503, message, []) from error
    # The question itself is not logged: a handler could type a customer's details.
    log.info(
        "question answered",
        extra={
            "fields": {
                "result": answer.result,
                "searched": [chunk.clause_id for chunk in answer.searched],
                "cited": [chunk.clause_id for chunk in answer.citations],
                "best_similarity": round(answer.searched[0].similarity, 3),
                "duration_ms": round((time.monotonic() - started) * 1000),
            }
        },
    )
    return answer
