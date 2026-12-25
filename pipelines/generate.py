"""Seeded generator for synthetic policies and FNOL claims (FR-M01, AC-06).

    uv run python -m pipelines generate --seed 42 --policies 5000 --claims 10000 \
        --as-of 2026-12-01 --out data/generated

Clean first, then inject. Ordinary claims are built so that they cannot trigger any
quality check or fraud indicator by accident. Each condition is then injected into an
exact number of claims, and truth.json records which ones. Tests compare what the
pipeline flags with truth.json; the pipeline itself never reads that file.

Same parameters, same bytes: one random generator, no clock, no global state, and money
held as whole pence. All people, vehicles and events are invented.
"""

import csv
import hashlib
import json
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from random import Random

GENERATOR_VERSION = "1.0.0"
POLICIES_FILE = "policies.csv"
FNOL_FILE = "fnol.json"
TRUTH_FILE = "truth.json"

# Share of all claims that gets each condition. At least one claim gets each, so that a
# small sample shows every condition too.
CLAIM_RATES = {
    "loss_outside_period": 0.03,
    "unknown_policy": 0.01,
    "malformed_registration": 0.02,
    "repeated_incident": 0.005,
    "zero_estimate": 0.003,
    "loss_after_report": 0.003,
    "early_loss": 0.04,
    "late_report": 0.03,
    "estimate_above_value": 0.02,
    "exclusion_circumstance": 0.03,
}
THEFT_WITHOUT_REPORT_RATE = 0.30  # share of thefts
FREQUENT_POLICY_RATE = 0.01  # share of policies
FREQUENT_CLAIMS = 5  # claims on each of those policies; the 4th and 5th are flagged
ORDINARY_MAX_CLAIMS = 3  # any other policy stays below the 4-claim limit

EARLY_DAYS = 14
LATE_DAYS = 30

COVER_TYPES = {"COMP": 60, "TPFT": 22, "TPO": 18}
# How often each loss type is claimed, by cover type. People mostly claim for what they
# believe is covered, so thefts are rarer on third-party-only policies.
LOSS_WEIGHTS = {
    "COMP": {
        "collision": 46,
        "theft": 8,
        "fire": 4,
        "windscreen": 20,
        "vandalism": 9,
        "flood": 5,
        "third_party_injury": 8,
    },
    "TPFT": {
        "collision": 40,
        "theft": 22,
        "fire": 9,
        "windscreen": 4,
        "vandalism": 4,
        "flood": 2,
        "third_party_injury": 19,
    },
    "TPO": {
        "collision": 52,
        "theft": 4,
        "fire": 2,
        "windscreen": 4,
        "vandalism": 3,
        "flood": 1,
        "third_party_injury": 34,
    },
}
# A circumstance is only given to a loss it can plausibly belong to.
CIRCUMSTANCES = {
    "unlicensed_driver": ("collision", "third_party_injury"),
    "alcohol_or_drugs": ("collision", "third_party_injury"),
    "hire_or_reward": ("collision", "third_party_injury"),
    "racing": ("collision",),
    "wear_or_breakdown": ("collision", "fire"),
    "keys_left_in_vehicle": ("theft",),
}
NO_CIRCUMSTANCE = "none_reported"

# make, model, price when new in pounds
VEHICLES = (
    ("Ford", "Fiesta", 17000),
    ("Ford", "Focus", 23000),
    ("Vauxhall", "Corsa", 18000),
    ("Vauxhall", "Astra", 24000),
    ("Toyota", "Yaris", 21000),
    ("Toyota", "Corolla", 28000),
    ("VW", "Polo", 20000),
    ("VW", "Golf", 27000),
    ("Nissan", "Qashqai", 29000),
    ("Kia", "Sportage", 31000),
    ("BMW", "3 Series", 42000),
    ("Tesla", "Model 3", 43000),
)
LETTERS = "ABCDEFGHJKLMNPRSTUVWXY"  # I, O, Q and Z left out: easily misread

DESCRIPTIONS = {
    "collision": (
        "Hit a low wall while parking.",
        "Skidded on a wet road and hit a kerb.",
        "Clipped a bollard when leaving a car park.",
        "Hit a tree branch lying across the road.",
    ),
    "collision_third_party": (
        "Bumped into the back of another car at a junction.",
        "Two cars touched while changing lanes.",
        "Reversed into a parked van.",
        "Collided with another car on a roundabout.",
    ),
    "theft": (
        "Car was gone from outside the house in the morning.",
        "Car was taken from a station car park.",
        "Car was missing after a shopping trip.",
    ),
    "fire": (
        "Smoke and then flames came from the engine bay.",
        "Car caught fire while parked.",
        "Fire spread to the car from a nearby bin.",
    ),
    "windscreen": (
        "Stone chip on the motorway cracked the windscreen.",
        "Long crack appeared across the windscreen.",
        "Rear window was broken by a falling branch.",
    ),
    "vandalism": (
        "Paintwork was scratched overnight.",
        "Door mirror was kicked off.",
        "Paint was sprayed on the bonnet.",
    ),
    "flood": (
        "Heavy rain flooded the street and water entered the car.",
        "Car was parked near a river that burst its banks.",
    ),
    "third_party_injury": (
        "A cyclist was knocked over at a junction.",
        "A pedestrian was hurt at a crossing.",
        "The driver of another car reported neck pain after the crash.",
    ),
}
CIRCUMSTANCE_NOTES = {
    "unlicensed_driver": "The driver did not hold a valid licence.",
    "alcohol_or_drugs": "The driver failed a breath test.",
    "hire_or_reward": "The car was carrying a paying passenger.",
    "racing": "It happened during a timed lap at a track.",
    "wear_or_breakdown": "A worn part had failed.",
    "keys_left_in_vehicle": "The keys had been left in the car.",
}

# Estimate ranges in pence. Windscreens stay under the cheapest vehicle's value.
WINDSCREEN_RANGE = (10_000, 90_000)
INJURY_RANGES = ((50_000, 500_000), (150_000, 2_500_000))
DAMAGE_RANGES = ((20_000, 150_000), (40_000, 350_000), (40_000, 350_000), (200_000, 900_000))
MIN_VALUE = 150_000


@dataclass(frozen=True)
class Policy:
    policy_no: str
    start_date: date
    end_date: date
    cover_type: str
    compulsory_excess: int  # all amounts in pence
    voluntary_excess: int
    young_driver_excess: int
    driver_age: int
    vehicle_reg: str
    make: str
    model: str
    year: int
    vehicle_value: int


@dataclass
class Claim:
    policy: Policy
    loss_date: date
    reported_at: datetime
    loss_type: str
    description: str
    estimate: int  # pence
    injuries: bool
    third_party: bool
    police_report_no: str | None
    channel: str
    vehicle_reg: str
    policy_no: str
    circumstance: str = NO_CIRCUMSTANCE
    injected: set[str] = field(default_factory=set)
    claim_id: str = ""


@dataclass(frozen=True)
class Dataset:
    policies: list[Policy]
    claims: list[Claim]
    truth: dict[str, list[str]]


def quota(rate: float, total: int) -> int:
    return max(1, round(rate * total))


def generate(seed: int, policy_count: int, claim_count: int, as_of: date) -> Dataset:
    """Build the whole data set in memory. Pure: depends only on its arguments."""
    rng = Random(seed)  # noqa: S311 - reproducible test data, not security
    policies = _policies(rng, policy_count, as_of)
    counts, frequent = _claims_per_policy(rng, policies, claim_count)

    # Loss dates already used per policy. Two ordinary claims never share a date, so only
    # injected repeats look like the same incident reported twice.
    used: dict[str, set[date]] = {policy.policy_no: set() for policy in policies}
    claims = [
        _ordinary_claim(rng, policy, as_of, used[policy.policy_no])
        for policy in policies
        for _ in range(counts[policy.policy_no])
    ]
    _inject(rng, claims, claim_count, frequent, as_of, used)
    claims += _repeat_incidents(rng, claims, claim_count, counts, frequent, as_of)
    claims += _unknown_policy_claims(rng, policies, claim_count, as_of)

    claims.sort(key=lambda claim: claim.reported_at)  # stable, so ties keep build order
    for number, claim in enumerate(claims, start=1):
        claim.claim_id = f"CLM-{number:06d}"
    return Dataset(policies, claims, _truth(claims, frequent))


# --- policies -------------------------------------------------------------------------


def _policies(rng: Random, count: int, as_of: date) -> list[Policy]:
    registrations: set[str] = set()
    policies = []
    for number in range(1, count + 1):
        # The latest start leaves at least 120 days in which a loss can happen.
        start = as_of - timedelta(days=rng.randint(120, 700))
        make, model, new_price = rng.choice(VEHICLES)
        year = rng.randint(2010, start.year)
        # Loses 11% of its value a year; whole pounds, rounded down to 50.
        value = new_price
        for _ in range(start.year - year):
            value = value * 89 // 100
        policies.append(
            Policy(
                policy_no=f"POL-{number:06d}",
                start_date=start,
                end_date=start + timedelta(days=364),
                cover_type=rng.choices(list(COVER_TYPES), list(COVER_TYPES.values()))[0],
                compulsory_excess=rng.choice((15_000, 25_000, 25_000, 35_000, 50_000)),
                voluntary_excess=rng.choice((0, 0, 10_000, 25_000)),
                young_driver_excess=rng.choice((30_000, 40_000, 50_000)),
                driver_age=min(rng.randint(18, 85), rng.randint(18, 85)),
                vehicle_reg=_registration(rng, registrations),
                make=make,
                model=model,
                year=year,
                vehicle_value=max(MIN_VALUE, value // 50 * 5_000),
            )
        )
    return policies


def _registration(rng: Random, used: set[str]) -> str:
    """A new registration in valid UK format. Year codes 30 to 49 are not issued yet
    (they start in 2030), so none of these should match a real vehicle."""
    while True:
        letters = "".join(rng.choice(LETTERS) for _ in range(5))
        registration = f"{letters[:2]}{rng.randint(30, 49)} {letters[2:]}"
        if registration not in used:
            used.add(registration)
            return registration


def _claims_per_policy(
    rng: Random, policies: list[Policy], claim_count: int
) -> tuple[Counter, set[str]]:
    """How many claims each policy gets, and which policies claim often."""
    numbers = [policy.policy_no for policy in policies]
    frequent = set(rng.sample(numbers, quota(FREQUENT_POLICY_RATE, len(numbers))))
    counts = Counter({number: FREQUENT_CLAIMS for number in frequent})
    remaining = claim_count - counts.total()
    remaining -= quota(CLAIM_RATES["unknown_policy"], claim_count)
    repeats = quota(CLAIM_RATES["repeated_incident"], claim_count)
    remaining -= repeats

    slots = [n for n in numbers if n not in frequent for _ in range(ORDINARY_MAX_CLAIMS)]
    if remaining < 0 or remaining + repeats > len(slots) * 9 // 10:
        raise ValueError(
            f"{claim_count} claims do not fit on {len(policies)} policies; "
            "use about 1 to 2.5 claims per policy"
        )
    counts.update(rng.sample(slots, remaining))
    return counts, frequent


# --- ordinary claims ------------------------------------------------------------------


def _reported(rng: Random, loss_date: date, days_later: int, as_of: date) -> datetime:
    day = min(loss_date + timedelta(days=days_later), as_of)
    return datetime.combine(day, time(rng.randint(8, 19), rng.randint(0, 59)), tzinfo=UTC)


def _ordinary_delay(rng: Random) -> int:
    return rng.choice((0, 0, 0, 1, 1, 2, 3, 5, 9, 20))


def _unused_date(rng: Random, used: set[date], first: date, last: date) -> date:
    while True:
        day = first + timedelta(days=rng.randint(0, (last - first).days))
        if day not in used:
            used.add(day)
            return day


def _ordinary_claim(rng: Random, policy: Policy, as_of: date, used: set[date]) -> Claim:
    first = policy.start_date + timedelta(days=EARLY_DAYS + 1)
    last = min(policy.end_date, as_of)
    loss_date = _unused_date(rng, used, first, last)
    weights = LOSS_WEIGHTS[policy.cover_type]
    loss_type = rng.choices(list(weights), list(weights.values()))[0]

    injury = loss_type == "third_party_injury"
    collision = loss_type == "collision"
    third_party = injury or (collision and rng.random() < 0.5)
    template = "collision_third_party" if collision and third_party else loss_type
    return Claim(
        policy=policy,
        loss_date=loss_date,
        reported_at=_reported(rng, loss_date, _ordinary_delay(rng), as_of),
        loss_type=loss_type,
        description=rng.choice(DESCRIPTIONS[template]),
        estimate=_estimate(rng, loss_type, policy.vehicle_value),
        injuries=injury or (collision and rng.random() < 0.06),
        third_party=third_party,
        police_report_no=_police_report(rng) if loss_type == "theft" else None,
        channel=rng.choice(("phone", "web", "app")),
        vehicle_reg=policy.vehicle_reg,
        policy_no=policy.policy_no,
    )


def _police_report(rng: Random) -> str:
    return f"PR-{rng.randint(100_000, 999_999)}"


def _estimate(rng: Random, loss_type: str, vehicle_value: int) -> int:
    if loss_type == "windscreen":
        low, high = WINDSCREEN_RANGE
    elif loss_type == "third_party_injury":
        low, high = rng.choice(INJURY_RANGES)
    elif loss_type in ("theft", "fire"):
        low, high = vehicle_value * 30 // 100, vehicle_value * 95 // 100
    else:
        low, high = rng.choice(DAMAGE_RANGES)
    if loss_type != "third_party_injury":
        high = min(high, vehicle_value * 95 // 100)  # own damage never exceeds the value
        low = min(low, high)
    return rng.randint(low, high) // 100 * 100  # whole pounds


# --- injected conditions --------------------------------------------------------------


def _inject(
    rng: Random,
    claims: list[Claim],
    claim_count: int,
    frequent: set[str],
    as_of: date,
    used: dict[str, set[date]],
) -> None:
    """Change an exact number of claims for each condition. Conditions that would undo
    each other (two different loss dates, two different estimates) never share a claim;
    the others may, so some claims carry several indicators, as in real life."""

    def pick(condition: str, eligible) -> list[Claim]:
        return _mark(rng, claims, condition, quota(CLAIM_RATES[condition], claim_count), eligible)

    dates = {"loss_outside_period", "early_loss", "loss_after_report"}

    for claim in pick("loss_outside_period", lambda c: c.policy_no not in frequent):
        start, end = claim.policy.start_date, claim.policy.end_date
        first, last = start - timedelta(days=60), start - timedelta(days=1)
        if end + timedelta(days=60) <= as_of and rng.random() < 0.5:
            first, last = end + timedelta(days=1), end + timedelta(days=60)
        claim.loss_date = _unused_date(rng, used[claim.policy_no], first, last)
        claim.reported_at = _reported(rng, claim.loss_date, rng.randint(0, 3), as_of)

    for claim in pick("early_loss", lambda c: not c.injected & dates):
        start = claim.policy.start_date
        claim.loss_date = _unused_date(
            rng, used[claim.policy_no], start, start + timedelta(days=EARLY_DAYS)
        )
        claim.reported_at = _reported(rng, claim.loss_date, _ordinary_delay(rng), as_of)

    for claim in pick("loss_after_report", lambda c: not c.injected & dates):
        claim.reported_at = _reported(rng, claim.loss_date, -rng.randint(1, 5), as_of)

    for claim in pick(
        "late_report",
        lambda c: "loss_after_report" not in c.injected and (as_of - c.loss_date).days > LATE_DAYS,
    ):
        longest = min(90, (as_of - claim.loss_date).days)
        claim.reported_at = _reported(
            rng, claim.loss_date, rng.randint(LATE_DAYS + 1, longest), as_of
        )

    for claim in pick("zero_estimate", lambda c: True):
        claim.estimate = 0

    for claim in pick(
        "estimate_above_value",
        lambda c: (
            "zero_estimate" not in c.injected
            and c.loss_type in ("collision", "theft", "fire", "flood")
        ),
    ):
        claim.estimate = claim.policy.vehicle_value * rng.randint(105, 160) // 100 // 100 * 100

    for claim in pick(
        "exclusion_circumstance",
        lambda c: any(c.loss_type in types for types in CIRCUMSTANCES.values()),
    ):
        fitting = [name for name, types in CIRCUMSTANCES.items() if claim.loss_type in types]
        claim.circumstance = rng.choice(fitting)
        claim.description += " " + CIRCUMSTANCE_NOTES[claim.circumstance]

    for claim in pick("malformed_registration", lambda c: True):
        claim.vehicle_reg = _malformed(rng, claim.vehicle_reg)

    thefts = sum(claim.loss_type == "theft" for claim in claims)
    if thefts:
        chosen = quota(THEFT_WITHOUT_REPORT_RATE, thefts)
        for claim in _mark(
            rng, claims, "theft_without_police_report", chosen, lambda c: c.loss_type == "theft"
        ):
            claim.police_report_no = None


def _mark(rng: Random, claims: list[Claim], condition: str, count: int, eligible) -> list[Claim]:
    chosen = rng.sample([claim for claim in claims if eligible(claim)], count)
    for claim in chosen:
        claim.injected.add(condition)
    return chosen


def _malformed(rng: Random, registration: str) -> str:
    """Typing mistakes that can never still be a valid registration."""
    return rng.choice(
        (
            registration[:-1],  # last letter missing
            registration[:2] + registration[3:],  # one digit missing
            registration + "7",  # extra character
            registration.replace(" ", "-"),  # wrong separator
        )
    )


def _repeat_incidents(
    rng: Random,
    claims: list[Claim],
    claim_count: int,
    counts: Counter,
    frequent: set[str],
    as_of: date,
) -> list[Claim]:
    """The same incident reported again under a new claim ID."""
    first_per_policy = {}
    for claim in claims:
        room = claim.policy_no not in frequent and counts[claim.policy_no] < ORDINARY_MAX_CLAIMS
        if room and not claim.injected and claim.reported_at.date() < as_of:
            first_per_policy.setdefault(claim.policy_no, claim)
    originals = rng.sample(
        list(first_per_policy.values()), quota(CLAIM_RATES["repeated_incident"], claim_count)
    )
    return [
        replace(
            original,
            reported_at=original.reported_at + timedelta(days=1),
            description="Second report. " + original.description,
            channel=rng.choice(("phone", "web", "app")),
            injected={"repeated_incident"},
        )
        # An ordinary report is at most 20 days late, so one more day is not a late report.
        for original in originals
    ]


def _unknown_policy_claims(
    rng: Random, policies: list[Policy], claim_count: int, as_of: date
) -> list[Claim]:
    claims = []
    for number in range(1, quota(CLAIM_RATES["unknown_policy"], claim_count) + 1):
        claim = _ordinary_claim(rng, rng.choice(policies), as_of, set())
        claim.policy_no = f"POL-9{number:05d}"  # real numbers stay below POL-900000
        claim.vehicle_reg = _registration(rng, set())
        claim.injected.add("unknown_policy")
        claims.append(claim)
    return claims


def _truth(claims: list[Claim], frequent: set[str]) -> dict[str, list[str]]:
    truth = {name: [] for name in (*CLAIM_RATES, "theft_without_police_report", "frequent_claims")}
    seen = Counter()
    for claim in claims:  # already in reporting order
        for condition in claim.injected:
            truth[condition].append(claim.claim_id)
        if claim.policy_no in frequent:
            seen[claim.policy_no] += 1
            if seen[claim.policy_no] > ORDINARY_MAX_CLAIMS:
                truth["frequent_claims"].append(claim.claim_id)
    return truth


# --- files ----------------------------------------------------------------------------


def _pounds(pence: int) -> str:
    return f"{pence // 100}.{pence % 100:02d}"


def _policy_row(policy: Policy) -> dict[str, str]:
    row = {name: str(getattr(policy, name)) for name in Policy.__dataclass_fields__}
    for name in ("compulsory_excess", "voluntary_excess", "young_driver_excess", "vehicle_value"):
        row[name] = _pounds(getattr(policy, name))
    return row


def _fnol_record(claim: Claim) -> dict:
    return {
        "claim_id": claim.claim_id,
        "policy_no": claim.policy_no,
        "loss_date": claim.loss_date.isoformat(),
        "reported_at": claim.reported_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "loss_type": claim.loss_type,
        "description": claim.description,
        "estimated_amount": claim.estimate / 100,
        "injuries": claim.injuries,
        "third_party_involved": claim.third_party,
        "police_report_no": claim.police_report_no,
        "vehicle_reg": claim.vehicle_reg,
        "channel": claim.channel,
        "circumstance": claim.circumstance,
    }


def write(dataset: Dataset, out_dir: Path, params: dict) -> dict:
    """Write policies.csv, fnol.json and truth.json. Returns the summary in truth.json."""
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / POLICIES_FILE).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=list(Policy.__dataclass_fields__), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(_policy_row(policy) for policy in dataset.policies)
    records = [_fnol_record(claim) for claim in dataset.claims]
    (out_dir / FNOL_FILE).write_bytes((json.dumps(records, indent=1) + "\n").encode())

    summary = {
        "generator_version": GENERATOR_VERSION,
        "params": params,
        "sha256": {
            name: hashlib.sha256((out_dir / name).read_bytes()).hexdigest()
            for name in (POLICIES_FILE, FNOL_FILE)
        },
        "counts": {
            "policies": len(dataset.policies),
            "claims": len(dataset.claims),
            **{name: len(ids) for name, ids in dataset.truth.items()},
        },
    }
    truth = {**summary, "claim_ids": dataset.truth}
    (out_dir / TRUTH_FILE).write_bytes((json.dumps(truth, indent=1) + "\n").encode())
    return summary


def run(seed: int, policy_count: int, claim_count: int, as_of: str, out_dir: Path) -> dict:
    params = {"seed": seed, "policies": policy_count, "claims": claim_count, "as_of": as_of}
    dataset = generate(seed, policy_count, claim_count, date.fromisoformat(as_of))
    return write(dataset, out_dir, params)
