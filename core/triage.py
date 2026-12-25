"""Triage score, preliminary route and time target (FR-M03, AC-02; manual CM-4.1, CM-4.2, CM-7.1).

Points add up and two thresholds give the route. There are no overrides, so the points
explain every route. The route only sorts the queue: a team leader decides (ADR-008).
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum

from core.coverage import Coverage

STANDARD_FROM = 30
COMPLEX_FROM = 60

INJURY_POINTS = 60
INDICATOR_POINTS = 30
COVERAGE_POINTS = 30
THIRD_PARTY_POINTS = 15
THEFT_OR_FIRE_POINTS = 15
# (upper limit in pounds, points); a higher estimate gets ABOVE_BANDS_POINTS.
ESTIMATE_BANDS = ((Decimal(1500), 0), (Decimal(5000), 15), (Decimal(15000), 30))
ABOVE_BANDS_POINTS = 60


class Route(StrEnum):
    FAST_TRACK = "FAST_TRACK"
    STANDARD = "STANDARD"
    COMPLEX = "COMPLEX"


# CM-7.1: calendar days from the report to a first decision.
TARGET_DAYS = {Route.FAST_TRACK: 2, Route.STANDARD: 5, Route.COMPLEX: 10}


@dataclass(frozen=True)
class Triage:
    route: Route
    score: int
    points: tuple[tuple[str, int], ...]  # what added to the score, for the screen


def triage(
    *,
    coverage: Coverage,
    indicator_count: int,
    estimated_amount: Decimal,
    injuries: bool,
    third_party: bool,
    loss_type: str,
) -> Triage:
    points = (
        ("injury", INJURY_POINTS if injuries else 0),
        ("fraud_indicators", INDICATOR_POINTS * indicator_count),
        ("coverage", COVERAGE_POINTS if coverage is not Coverage.COVERED else 0),
        ("third_party", THIRD_PARTY_POINTS if third_party else 0),
        ("theft_or_fire", THEFT_OR_FIRE_POINTS if loss_type in ("theft", "fire") else 0),
        ("estimate", _estimate_points(estimated_amount)),
    )
    score = sum(value for _, value in points)
    if score >= COMPLEX_FROM:
        route = Route.COMPLEX
    elif score >= STANDARD_FROM:
        route = Route.STANDARD
    else:
        route = Route.FAST_TRACK
    return Triage(route, score, tuple((name, value) for name, value in points if value))


def decision_due_at(route: Route, reported_at: datetime) -> datetime:
    return reported_at + timedelta(days=TARGET_DAYS[route])


def _estimate_points(amount: Decimal) -> int:
    for limit, points in ESTIMATE_BANDS:
        if amount <= limit:
            return points
    return ABOVE_BANDS_POINTS
