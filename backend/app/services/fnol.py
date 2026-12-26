"""Capture one online claim: check it, run the rules, save it with its audit row.

The rules are the pipeline's own (process_fnol, ADR-010). Everything here happens in the
request's single transaction, so a claim is stored with its route and its history or not
at all.
"""

from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import func, insert, select, text
from sqlalchemy.orm import Session

from backend.app.db.models import AuditEntry, Claim, TriagedClaim, TriageScore
from backend.app.db.queries.policies import get_policy
from backend.app.errors import ErrorDetail, RequestProblem
from pipelines.fnol import InvalidFnol, process_fnol


def _refused(field: str, problem: str) -> RequestProblem:
    details = [ErrorDetail(field=f"body.{field}", problem=problem)]
    return RequestProblem(422, "Request validation failed", details)


def _lock_policy(session: Session, policy_no: str) -> None:
    """Claims on one policy take turns until the transaction ends.

    An indicator counts the earlier claims on the policy. Two claims arriving together
    would each miss the other, and the next batch would give a different answer. The app
    role cannot lock policy rows (ADR-009), so this is an advisory lock.
    """
    session.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(policy_no, 0))))


def _policy_for_rules(session: Session, policy_no: str) -> dict:
    """The policy with its vehicle, in the shape process_fnol documents."""
    found = get_policy(session, policy_no)
    if found is None:
        raise _refused("policy_no", "No policy has this number")
    policy, vehicle = found
    return {
        **{column.key: getattr(policy, column.key) for column in policy.__table__.columns},
        **{
            name: getattr(vehicle, name) if vehicle else None
            for name in ("registration", "make", "model", "value")
        },
    }


def create_claim(
    session: Session,
    *,
    policy_no: str,
    loss_date: date,
    loss_type: str,
    circumstance: str,
    description: str,
    estimated_amount: Decimal,
    injuries: bool,
    third_party: bool,
    police_report_no: str | None,
    confirm_duplicate: bool,
    submitted: dict,
    user_id: int,
    request_id: str,
) -> str:
    """Store the claim and return its ID. Raises RequestProblem if it is refused.

    `submitted` is the JSON as received. It is kept in the audit row, which can never be
    changed (ADR-010, amendment 1).
    """
    _lock_policy(session, policy_no)
    # After the lock, so that report times on a policy follow the order of saving.
    reported_at = datetime.now(UTC)
    if loss_date > reported_at.date():
        raise _refused("loss_date", "The loss date is in the future (UTC)")

    policy = _policy_for_rules(session, policy_no)
    earlier = [
        dict(row._mapping)
        for row in session.execute(
            select(Claim.claim_id, Claim.reported_at, Claim.loss_date, Claim.loss_type)
            .where(Claim.policy_no == policy_no)
            .order_by(Claim.reported_at.desc(), Claim.claim_id.desc())
        )
    ]
    same_incident = [
        claim["claim_id"]
        for claim in earlier
        if (claim["loss_date"], claim["loss_type"]) == (loss_date, loss_type)
    ]
    if same_incident and not confirm_duplicate:
        raise RequestProblem(
            409,
            "This policy already has a claim for the same loss date and loss type. "
            "Send confirm_duplicate: true if this is another incident",
            [ErrorDetail(field="existing_claim_id", problem=same_incident[0])],
        )

    number = session.scalar(text("SELECT nextval('online_claim_number')"))
    record = {
        "claim_id": f"CLM-API-{number:06d}",
        "policy_no": policy_no,
        "loss_date": loss_date.isoformat(),
        "reported_at": reported_at.isoformat(),
        "loss_type": loss_type,
        "circumstance": circumstance,
        "description": description,
        "estimated_amount": str(estimated_amount),
        "injuries": injuries,
        "third_party_involved": third_party,
        "police_report_no": police_report_no,
    }
    try:
        processed = process_fnol(record, policy, earlier)
    except InvalidFnol as error:
        # A problem reads "field: reason" and the reason can repeat the submitted value,
        # so only the field name goes back to the client.
        fields = [problem.partition(":")[0] for problem in error.problems]
        raise RequestProblem(
            422,
            "Request validation failed",
            [ErrorDetail(field=f"body.{field}", problem="Not accepted") for field in fields],
        ) from None

    claim_id = processed.claim["claim_id"]
    session.execute(insert(Claim).values(**processed.claim, source="api"))
    session.execute(insert(TriageScore).values(**processed.gold.triage))
    session.execute(insert(TriagedClaim).values(**processed.gold.view))
    session.execute(
        insert(AuditEntry).values(
            actor_id=user_id,
            actor_type="user",
            action="CLAIM_CREATED",
            entity_type="claim",
            entity_id=claim_id,
            after={
                "status": "NEW",
                "preliminary_route": processed.gold.triage["preliminary_route"],
                "submitted": submitted,
            },
            request_id=request_id,
        )
    )
    return claim_id
