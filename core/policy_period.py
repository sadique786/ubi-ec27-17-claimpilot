"""Policy-period rule: is a loss date inside the policy's period of cover? (FR-M02)

Lives in core/ (D6, ADR-007) because it is a business rule: the batch pipeline and,
from M2, the online FNOL path must give the same answer. Pure function, no I/O.

Both ends are inclusive for now. The policy wording written in M2 defines the exact
boundary; if it differs, this function and its tests change together.
"""

from datetime import date


def loss_within_period(loss_date: date, start_date: date, end_date: date) -> bool:
    return start_date <= loss_date <= end_date
