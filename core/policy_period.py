"""Policy-period rule: is a loss date inside the policy's period of cover? (FR-M02)

Lives in core/ (D6, ADR-007) because it is a business rule: the batch pipeline and
the online FNOL path must give the same answer. Pure function, no I/O.

Both days are included, as clause PW-1.3 of the policy wording says.
"""

from datetime import date


def loss_within_period(loss_date: date, start_date: date, end_date: date) -> bool:
    return start_date <= loss_date <= end_date
