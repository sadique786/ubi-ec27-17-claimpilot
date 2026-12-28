"""The details of a claim's photos (FR-G01). The photos themselves never reach the server.

So the type, size and checksum are what the browser reports, and nothing here can check
them against a file.
"""

from sqlalchemy import Row, insert, select
from sqlalchemy.orm import Session

from backend.app.db.models import AuditEntry, Claim, ClaimPhoto, User
from backend.app.errors import RequestProblem

MAX_PHOTOS = 10  # per claim


def list_photos(session: Session, claim_id: str) -> list[Row]:
    """Oldest first, with the username of who added each one."""
    columns = [column for column in ClaimPhoto.__table__.columns if column.key != "added_by"]
    return list(
        session.execute(
            select(*columns, User.username.label("added_by"))
            .join_from(ClaimPhoto, User, User.id == ClaimPhoto.added_by)
            .where(ClaimPhoto.claim_id == claim_id)
            .order_by(ClaimPhoto.id)
        ).all()
    )


def add_photo(
    session: Session, claim_id: str, photo: dict, *, user_id: int, request_id: str
) -> None:
    """Save the details with their audit row, in the request's single transaction."""
    # The lock makes requests for one claim take turns, so two at once cannot pass the limit.
    if session.get(Claim, claim_id, with_for_update=True) is None:
        raise RequestProblem(404, "Claim not found", [])
    saved = session.scalars(select(ClaimPhoto.sha256).where(ClaimPhoto.claim_id == claim_id)).all()
    if photo["sha256"] in saved:
        raise RequestProblem(409, "This photo is already on the claim", [])
    if len(saved) >= MAX_PHOTOS:
        raise RequestProblem(409, f"A claim can have at most {MAX_PHOTOS} photos", [])
    photo_id = session.scalar(
        insert(ClaimPhoto)
        .values(**photo, claim_id=claim_id, added_by=user_id)
        .returning(ClaimPhoto.id)
    )
    session.execute(
        insert(AuditEntry).values(
            actor_id=user_id,
            actor_type="user",
            action="PHOTO_DETAILS_ADDED",
            entity_type="claim",
            entity_id=claim_id,
            after={"photo_id": photo_id, **photo},
            request_id=request_id,
        )
    )
