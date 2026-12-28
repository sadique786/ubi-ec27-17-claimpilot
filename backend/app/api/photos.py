"""The details of a claim's photos: name, type, size, checksum and caption (FR-G01)."""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from backend.app.api.claims import NO_NULL_CHARACTER, FromRow
from backend.app.api.deps import CurrentUser, SessionDep, get_current_user
from backend.app.api.policies import RecordId
from backend.app.db.queries.claims import claim_exists
from backend.app.errors import error_responses, request_id_of
from backend.app.services import photos as service

MAX_BYTES = 10 * 1024 * 1024
# No path, no control characters, and none that turn the direction of the text, which can
# make a name look like another one.
FILE_NAME = r"^[^/\\\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]+$"

router = APIRouter(
    prefix="/claims/{claim_id}/photos",
    tags=["photos"],
    dependencies=[Depends(get_current_user)],
    responses=error_responses(401, 404, 422),
)

MediaType = Literal["image/jpeg", "image/png", "image/webp"]


class NewPhoto(BaseModel):
    """What the browser reports about a file. The file itself is not part of the request."""

    model_config = ConfigDict(extra="forbid")

    file_name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=255, pattern=FILE_NAME),
    ]
    media_type: MediaType
    size_bytes: Annotated[int, Field(strict=True, ge=1, le=MAX_BYTES)]
    sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    caption: (
        Annotated[
            str,
            StringConstraints(strip_whitespace=True, max_length=200, pattern=NO_NULL_CHARACTER),
        ]
        | None
    ) = None


class PhotoOut(FromRow):
    id: int
    file_name: str
    media_type: MediaType
    size_bytes: int
    sha256: str
    caption: str | None
    added_by: str
    added_at: datetime


class ClaimPhotos(BaseModel):
    items: list[PhotoOut]  # oldest first, at most 10


@router.get("", response_model=ClaimPhotos)
def read_photos(session: SessionDep, claim_id: RecordId) -> ClaimPhotos:
    if not claim_exists(session, claim_id):
        raise HTTPException(status_code=404, detail="Claim not found")
    return ClaimPhotos(
        items=[PhotoOut.model_validate(row) for row in service.list_photos(session, claim_id)]
    )


@router.post("", status_code=201, response_model=ClaimPhotos, responses=error_responses(409))
def add_photo(
    session: SessionDep, user: CurrentUser, request: Request, claim_id: RecordId, photo: NewPhoto
) -> ClaimPhotos:
    """Save the details of one photo. 409 if the claim has this photo or ten photos already."""
    details = {**photo.model_dump(), "caption": photo.caption or None}
    service.add_photo(
        session, claim_id, details, user_id=user.id, request_id=request_id_of(request)
    )
    return read_photos(session, claim_id)
