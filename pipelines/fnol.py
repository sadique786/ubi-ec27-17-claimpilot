"""One online FNOL claim through the same Silver and Gold functions as the batch (ER-A,
ADR-010). No database and no HTTP: the backend passes in what it read and saves the rows.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from pipelines.gold import GoldRows, build_gold, loss_dates_reported_before
from pipelines.silver import parse_claim


class InvalidFnol(ValueError):
    """The record cannot be accepted. `problems` lists every problem, as in the batch."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class ProcessedFnol:
    claim: dict  # claims intake columns, without source and run_id
    gold: GoldRows


def process_fnol(
    record: dict, policy: dict | None, earlier_claims: Iterable[dict]
) -> ProcessedFnol:
    """Validate one raw FNOL record and compute its rule results.

    `policy` is the policy with its vehicle, or None when the number was not found.
    `earlier_claims` are the claims already stored on that policy.
    """
    claim, problems = parse_claim(record)
    if problems:
        raise InvalidFnol(problems)
    if policy is not None and policy["policy_no"] != claim["policy_no"]:
        raise ValueError("the policy passed in is not the one named in the record")
    if policy is None:
        claim["policy_no"] = None  # a foreign key, so an unknown number is stored as NULL
    earlier = [] if policy is None else loss_dates_reported_before(claim, earlier_claims)
    # Received facts that have no column on claims.
    for name in ("vehicle_reg", "channel"):
        del claim[name]
    return ProcessedFnol(claim, build_gold(claim, policy, earlier))
