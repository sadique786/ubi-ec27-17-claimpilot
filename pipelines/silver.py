"""Silver: typed, validated, de-duplicated and joined records (ADR-003).

Every function here is pure: DataFrames and lists in, DataFrames out, no database and
no clock. Nothing is dropped silently: each record that does not reach Silver appears
in the rejected table with a reason.

Duplicate rule (decided 5 Dec 2026):
- exact duplicates (every field identical): one copy is kept, the extra copies are
  recorded as rejected with reason "exact_duplicate_removed";
- conflicting duplicates (same key, different content): ALL copies are rejected with
  reason "conflicting_duplicate", because choosing one would be a guess.
"""

import json
import re
from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from core.coverage import CIRCUMSTANCES
from core.policy_period import loss_within_period

COVER_TYPES = ("TPO", "TPFT", "COMP")
LOSS_TYPES = (
    "collision",
    "theft",
    "fire",
    "windscreen",
    "vandalism",
    "flood",
    "third_party_injury",
)
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# A null character or half of a surrogate pair: valid in JSON, refused by PostgreSQL.
UNSTORABLE_TEXT = re.compile("[\x00\ud800-\udfff]")
MONEY = pa.decimal128(12, 2)
MONEY_LIMIT = Decimal(10) ** 10  # numeric(12,2) holds ten digits before the point

POLICIES_SCHEMA = pa.schema(
    [
        ("policy_no", pa.string()),
        ("start_date", pa.date32()),
        ("end_date", pa.date32()),
        ("cover_type", pa.string()),
        ("compulsory_excess", MONEY),
        ("voluntary_excess", MONEY),
        ("young_driver_excess", MONEY),
        ("driver_age", pa.int32()),
        ("vehicle_reg", pa.string()),
        ("make", pa.string()),
        ("model", pa.string()),
        ("year", pa.int32()),
        ("vehicle_value", MONEY),
    ]
)

CLAIMS_SCHEMA = pa.schema(
    [
        ("claim_id", pa.string()),
        ("policy_no", pa.string()),  # as received, also for orphans (decided 5 Dec 2026)
        ("policy_found", pa.bool_()),
        ("loss_in_period", pa.bool_()),  # null when the policy was not found
        ("loss_date", pa.date32()),
        ("reported_at", pa.timestamp("us", tz="UTC")),
        ("loss_type", pa.string()),
        ("description", pa.string()),
        ("estimated_amount", MONEY),
        ("injuries", pa.bool_()),
        ("third_party", pa.bool_()),
        ("police_report_no", pa.string()),
        ("vehicle_reg", pa.string()),
        ("channel", pa.string()),
        ("circumstance", pa.string()),
    ]
)

REJECTED_SCHEMA = pa.schema(
    [
        ("source", pa.string()),
        ("record_key", pa.string()),
        ("reason", pa.string()),
        ("raw_record", pa.string()),
    ]
)


# --- field parsers: each returns the parsed value or raises ValueError(reason) -------


def _text(record: dict, field: str, required: bool = True) -> str | None:
    value = record.get(field)
    if value is None or (isinstance(value, str) and value.strip() == ""):
        if required:
            raise ValueError(f"{field}: missing")
        return None
    if not isinstance(value, str):
        raise ValueError(f"{field}: not text")
    if UNSTORABLE_TEXT.search(value):
        raise ValueError(f"{field}: contains a character that cannot be stored")
    return value.strip()


def _date(record: dict, field: str) -> date:
    value = _text(record, field)
    if not DATE_PATTERN.match(value):
        raise ValueError(f"{field}: not YYYY-MM-DD")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"{field}: impossible date") from None


def _timestamp(record: dict, field: str) -> datetime:
    value = _text(record, field)
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        raise ValueError(f"{field}: not an ISO-8601 timestamp") from None
    if parsed.tzinfo is None:
        raise ValueError(f"{field}: timezone missing")
    try:
        return parsed.astimezone(UTC)
    except OverflowError:  # year 1 or 9999, pushed out of range by the offset
        raise ValueError(f"{field}: impossible time") from None


def _money(record: dict, field: str) -> Decimal:
    value = record.get(field)
    if value is None or isinstance(value, bool) or value == "":
        raise ValueError(f"{field}: missing")
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        raise ValueError(f"{field}: not a number") from None
    if not amount.is_finite():
        raise ValueError(f"{field}: not a number")
    if amount < 0:
        raise ValueError(f"{field}: negative")
    if amount >= MONEY_LIMIT:
        raise ValueError(f"{field}: too large")
    if amount != amount.quantize(Decimal("0.01")):
        raise ValueError(f"{field}: more than 2 decimal places")
    return amount.quantize(Decimal("0.01"))


def _integer(record: dict, field: str) -> int:
    value = record.get(field)
    try:
        if isinstance(value, bool):
            raise ValueError
        number = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError(f"{field}: not an integer") from None
    if abs(number) >= 2**31:
        raise ValueError(f"{field}: too large")
    return number


def _boolean(record: dict, field: str) -> bool:
    value = record.get(field)
    if not isinstance(value, bool):
        raise ValueError(f"{field}: not true/false")
    return value


def _choice(record: dict, field: str, allowed: tuple[str, ...]) -> str:
    value = _text(record, field)
    if value not in allowed:
        raise ValueError(f"{field}: {value!r} not allowed")
    return value


def _circumstance(record: dict) -> str:
    """A record without the field reported no circumstance (policy wording PW-N.6)."""
    if record.get("circumstance") is None:
        return "none_reported"
    return _choice(record, "circumstance", CIRCUMSTANCES)


def _collect(parsers: dict, record: dict) -> tuple[dict, list[str]]:
    """Run every parser so a record reports all its problems at once, not only the first."""
    parsed, errors = {}, []
    for field, parse in parsers.items():
        try:
            parsed[field] = parse(record)
        except ValueError as error:
            errors.append(str(error))
    return parsed, errors


# --- de-duplication -------------------------------------------------------------------


def canonical(record: dict) -> str:
    """One stable text form per record, used both to compare duplicates and to store
    rejected rows exactly as received."""
    return json.dumps(record, sort_keys=True, default=str)


def split_duplicates(records: list[dict], key: str, source: str) -> tuple[list[dict], list[dict]]:
    """Return (unique records, rejected rows) following the duplicate rule above."""
    by_key: dict[str, list[dict]] = defaultdict(list)
    for record in records:
        by_key[str(record.get(key))].append(record)

    kept, rejected = [], []
    for record_key, group in by_key.items():
        forms = {canonical(record) for record in group}
        if len(forms) == 1:
            kept.append(group[0])
            rejected += [
                _rejected(source, record_key, "exact_duplicate_removed", r) for r in group[1:]
            ]
        else:
            rejected += [_rejected(source, record_key, "conflicting_duplicate", r) for r in group]
    return kept, rejected


def _rejected(source: str, record_key: str, reason: str, record: dict) -> dict:
    return {
        "source": source,
        "record_key": UNSTORABLE_TEXT.sub("\ufffd", record_key),
        "reason": reason,
        "raw_record": canonical(record),
    }


# --- policies -------------------------------------------------------------------------

POLICY_PARSERS = {
    "policy_no": lambda r: _text(r, "policy_no"),
    "start_date": lambda r: _date(r, "start_date"),
    "end_date": lambda r: _date(r, "end_date"),
    "cover_type": lambda r: _choice(r, "cover_type", COVER_TYPES),
    "compulsory_excess": lambda r: _money(r, "compulsory_excess"),
    "voluntary_excess": lambda r: _money(r, "voluntary_excess"),
    "young_driver_excess": lambda r: _money(r, "young_driver_excess"),
    "driver_age": lambda r: _integer(r, "driver_age"),
    "vehicle_reg": lambda r: _text(r, "vehicle_reg"),
    "make": lambda r: _text(r, "make"),
    "model": lambda r: _text(r, "model"),
    "year": lambda r: _integer(r, "year"),
    "vehicle_value": lambda r: _money(r, "vehicle_value"),
}


def build_policies(raw: pd.DataFrame) -> tuple[pd.DataFrame, list[dict]]:
    """Raw policy CSV rows (all text) → (valid Silver policies, rejected rows)."""
    records = raw.to_dict("records")
    unique, rejected = split_duplicates(records, "policy_no", "policies")
    valid = []
    for record in unique:
        parsed, errors = _collect(POLICY_PARSERS, record)
        if not errors and parsed["end_date"] <= parsed["start_date"]:
            errors.append("end_date: not after start_date")
        if not errors and parsed["vehicle_value"] == 0:
            errors.append("vehicle_value: zero")
        if errors:
            rejected.append(
                _rejected("policies", str(record.get("policy_no")), "; ".join(errors), record)
            )
        else:
            valid.append(parsed)
    frame = pd.DataFrame(valid, columns=POLICIES_SCHEMA.names)
    return frame.sort_values("policy_no", ignore_index=True), rejected


# --- claims ---------------------------------------------------------------------------

CLAIM_PARSERS = {
    "claim_id": lambda r: _text(r, "claim_id"),
    "policy_no": lambda r: _text(r, "policy_no"),
    "loss_date": lambda r: _date(r, "loss_date"),
    "reported_at": lambda r: _timestamp(r, "reported_at"),
    "loss_type": lambda r: _choice(r, "loss_type", LOSS_TYPES),
    "description": lambda r: _text(r, "description"),
    "estimated_amount": lambda r: _money(r, "estimated_amount"),
    "injuries": lambda r: _boolean(r, "injuries"),
    "third_party": lambda r: _boolean(r, "third_party_involved"),
    "police_report_no": lambda r: _text(r, "police_report_no", required=False),
    "vehicle_reg": lambda r: _text(r, "vehicle_reg", required=False),
    "channel": lambda r: _text(r, "channel", required=False),
    "circumstance": _circumstance,
}


def parse_claim(record: dict) -> tuple[dict, list[str]]:
    """One raw FNOL record → (typed values, problems). Used by the batch and by process_fnol."""
    return _collect(CLAIM_PARSERS, record)


def build_claims(
    raw_records: list[dict], policies: pd.DataFrame
) -> tuple[pd.DataFrame, list[dict]]:
    """Raw FNOL records → (valid Silver claims joined to policies, rejected rows).

    Orphan claims (policy number not found) are kept: policy_found is False and the
    policy number is preserved exactly as received.
    """
    objects = [record for record in raw_records if isinstance(record, dict)]
    unique, rejected = split_duplicates(objects, "claim_id", "fnol")
    rejected += [
        _rejected("fnol", "", "record: not a JSON object", record)
        for record in raw_records
        if not isinstance(record, dict)
    ]
    valid = []
    for record in unique:
        parsed, errors = parse_claim(record)
        if errors:
            rejected.append(
                _rejected("fnol", str(record.get("claim_id")), "; ".join(errors), record)
            )
        else:
            valid.append(parsed)

    claims = pd.DataFrame(
        valid,
        columns=[n for n in CLAIMS_SCHEMA.names if n not in ("policy_found", "loss_in_period")],
    )
    periods = policies[["policy_no", "start_date", "end_date"]]
    joined = claims.merge(periods, on="policy_no", how="left", validate="many_to_one")
    joined["policy_found"] = joined["start_date"].notna()
    joined["loss_in_period"] = [
        loss_within_period(loss, start, end) if found else None
        for loss, start, end, found in zip(
            joined["loss_date"],
            joined["start_date"],
            joined["end_date"],
            joined["policy_found"],
            strict=True,
        )
    ]
    joined = joined[CLAIMS_SCHEMA.names]
    return joined.sort_values("claim_id", ignore_index=True), rejected


def rejected_frame(rows: list[dict]) -> pd.DataFrame:
    frame = pd.DataFrame(rows, columns=REJECTED_SCHEMA.names)
    return frame.sort_values(REJECTED_SCHEMA.names, ignore_index=True)


# --- writing ----------------------------------------------------------------------------


def write_parquet(frame: pd.DataFrame, schema: pa.Schema, path: Path) -> None:
    """Write with an explicit schema, sorted rows and fixed column order, so the same
    input always produces byte-identical files (and therefore equal checksums)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = frame[schema.names].astype(object).where(frame[schema.names].notna(), None)
    table = pa.Table.from_pylist(rows.to_dict("records"), schema=schema)
    pq.write_table(table, path, compression="snappy")
