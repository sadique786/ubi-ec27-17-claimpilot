"""POST /chat: a question about the documents, answered with its sources (FR-M05)."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from backend.app.api.claims import NO_NULL_CHARACTER
from backend.app.api.deps import SessionDep, get_current_user
from backend.app.api.policies import CoverType
from backend.app.errors import error_responses
from backend.app.services.chat import ask

router = APIRouter(
    prefix="/chat",
    tags=["chat"],
    dependencies=[Depends(get_current_user)],
    responses=error_responses(401),
)


class ChatQuestion(BaseModel):
    """Every question stands alone: earlier questions are not remembered."""

    model_config = ConfigDict(extra="forbid")

    question: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=500, pattern=NO_NULL_CHARACTER
        ),
    ]
    cover_type: Annotated[
        CoverType | None, Field(description="Search only clauses that apply to this cover type")
    ] = None
    document: Annotated[
        Literal["motor_policy_wording", "claims_handling_manual"] | None,
        Field(description="Search only this document"),
    ] = None


class Citation(BaseModel):
    """One clause the answer rests on. All of it comes from the database, not the model."""

    document: str
    section: str
    clause_id: str
    title: str
    text: str


class SearchedClause(BaseModel):
    clause_id: str
    similarity: float


class ChatAnswer(BaseModel):
    answerable: bool
    answer: str  # "Not found in the available sources." when answerable is false
    citations: list[Citation]
    searched: list[SearchedClause]  # what the search found, closest first, also for a refusal


@router.post("", response_model=ChatAnswer, responses=error_responses(422))
def answer_a_question(request: Request, session: SessionDep, body: ChatQuestion) -> ChatAnswer:
    settings = request.app.state.settings
    answer = ask(session, settings, body.question, body.cover_type, body.document)
    return ChatAnswer(
        answerable=answer.result == "ANSWERED",
        answer=answer.text,
        citations=[
            Citation(
                document=chunk.document,
                section=chunk.section,
                clause_id=chunk.clause_id,
                title=chunk.title,
                text=chunk.text,
            )
            for chunk in answer.citations
        ],
        searched=[
            SearchedClause(clause_id=chunk.clause_id, similarity=round(chunk.similarity, 3))
            for chunk in answer.searched
        ],
    )
