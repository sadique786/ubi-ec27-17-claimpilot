"""The seven data quality checks (assignment 6.4). Results go to dq_results.

WARN checks record a problem and the claim stays: a suspicious claim still needs a person
to look at it. The one BLOCK check guards AC-02 and stops the publish.
"""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import UTC, date
from decimal import Decimal

from core.validators import valid_registration

ESTIMATE_CAP = Decimal(500_000)
SAMPLE_SIZE = 20
DUPLICATE_CHECK = "no_duplicate_claims"


@dataclass(frozen=True)
class CheckResult:
    check_name: str
    layer: str
    severity: str
    checked_count: int
    failed_ids: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return not self.failed_ids

    def as_row(self) -> dict:
        return {
            "check_name": self.check_name,
            "layer": self.layer,
            "severity": self.severity,
            "passed": self.passed,
            "checked_count": self.checked_count,
            "failed_count": len(self.failed_ids),
            "sample_ids": list(self.failed_ids[:SAMPLE_SIZE]),
        }


class QualityGateError(RuntimeError):
    """A BLOCK check failed, so the run must not be published."""

    def __init__(self, result: CheckResult) -> None:
        super().__init__(f"{result.check_name} failed for {len(result.failed_ids)} records")
        self.result = result


def _warn(name: str, checked: int, failed_ids: Iterable[str]) -> CheckResult:
    return CheckResult(name, "silver", "WARN", checked, tuple(sorted(failed_ids)))


def silver_checks(
    policies: list[dict], claims: list[dict], rejected: list[dict], run_date: date
) -> list[CheckResult]:
    """Checks 1 to 6, on the rows of this run's Silver files."""
    with_policy = [c for c in claims if c["policy_found"]]
    registrations = [(p["policy_no"], p["vehicle_reg"]) for p in policies]
    registrations += [(c["claim_id"], c["vehicle_reg"]) for c in claims if c["vehicle_reg"]]
    rejected_claims = [r for r in rejected if r["source"] == "fnol"]
    resent = {r["record_key"] for r in rejected_claims if "duplicate" in r["reason"]}
    return [
        _warn(
            "loss_date_within_policy_period",
            len(with_policy),
            (c["claim_id"] for c in with_policy if not c["loss_in_period"]),
        ),
        _warn(
            "policy_number_exists",
            len(claims),
            (c["claim_id"] for c in claims if not c["policy_found"]),
        ),
        _warn(
            "vehicle_registration_format",
            len(registrations),
            (key for key, registration in registrations if not valid_registration(registration)),
        ),
        _warn(
            DUPLICATE_CHECK,
            len(claims) + len(rejected_claims),
            resent | _repeated_incidents(claims),
        ),
        _warn(
            "estimate_plausible",
            len(claims),
            (c["claim_id"] for c in claims if not 0 < c["estimated_amount"] <= ESTIMATE_CAP),
        ),
        _warn(
            "dates_in_order",
            len(claims),
            (
                c["claim_id"]
                for c in claims
                if not c["loss_date"] <= c["reported_at"].astimezone(UTC).date() <= run_date
            ),
        ),
    ]


def _repeated_incidents(claims: list[dict]) -> set[str]:
    """Later claims with the same policy, loss date and loss type as an earlier one."""
    seen, repeated = set(), set()
    for claim in sorted(claims, key=lambda c: (c["reported_at"], c["claim_id"])):
        incident = (claim["policy_no"], claim["loss_date"], claim["loss_type"])
        if incident in seen:
            repeated.add(claim["claim_id"])
        seen.add(incident)
    return repeated


def add_changed_claims(checks: list[CheckResult], claim_ids: Iterable[str]) -> list[CheckResult]:
    """Count claim IDs that PostgreSQL already holds with different facts as duplicates."""
    return [
        replace(check, failed_ids=tuple(sorted({*check.failed_ids, *claim_ids})))
        if check.check_name == DUPLICATE_CHECK
        else check
        for check in checks
    ]


def one_route_check(claim_count: int, without_route: Iterable[str]) -> CheckResult:
    """Check 7: every claim has exactly one preliminary route (AC-02)."""
    return CheckResult(
        "one_route_per_claim", "gold", "BLOCK", claim_count, tuple(sorted(without_route))
    )
