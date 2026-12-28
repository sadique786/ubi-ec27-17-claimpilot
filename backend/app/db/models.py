"""ORM mappings of tables that Alembic creates.

These classes only describe existing tables so queries can be written in Python.
They never create or alter anything (ER-B): Base.metadata.create_all is never called.
tests/api/test_seed_and_models.py fails if a mapping drifts from the migrated schema.
Only tables the backend uses so far are mapped.
"""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import ForeignKey, Numeric, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str]
    password_hash: Mapped[str]
    role: Mapped[str]
    is_active: Mapped[bool]
    created_at: Mapped[datetime]


class Policy(Base):
    __tablename__ = "policies"

    policy_no: Mapped[str] = mapped_column(primary_key=True)
    start_date: Mapped[date]
    end_date: Mapped[date]
    cover_type: Mapped[str]
    compulsory_excess: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    voluntary_excess: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    young_driver_excess: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    driver_age: Mapped[int]


class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[int] = mapped_column(primary_key=True)
    policy_no: Mapped[str] = mapped_column(ForeignKey("policies.policy_no"))
    registration: Mapped[str]
    make: Mapped[str]
    model: Mapped[str]
    year: Mapped[int]
    value: Mapped[Decimal] = mapped_column(Numeric(12, 2))


class Claim(Base):
    __tablename__ = "claims"

    # intake
    claim_id: Mapped[str] = mapped_column(primary_key=True)
    policy_no: Mapped[str | None] = mapped_column(ForeignKey("policies.policy_no"))
    loss_date: Mapped[date]
    reported_at: Mapped[datetime]
    loss_type: Mapped[str]
    description: Mapped[str]
    estimated_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    injuries: Mapped[bool]
    third_party: Mapped[bool]
    police_report_no: Mapped[str | None]
    circumstance: Mapped[str]
    source: Mapped[str]
    run_id: Mapped[UUID | None]
    created_at: Mapped[datetime]
    # workflow
    status: Mapped[str]
    disposition: Mapped[str | None]
    settlement_offer_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    # use_alter: the two tables point at each other.
    decided_recommendation_id: Mapped[int | None] = mapped_column(
        ForeignKey("recommendations.id", use_alter=True)
    )
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime | None]
    version: Mapped[int]


class TriageScore(Base):
    """The rule results of one claim, with the reasons behind them."""

    __tablename__ = "triage_scores"

    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.claim_id"), primary_key=True)
    preliminary_route: Mapped[str]
    score: Mapped[int]
    score_points: Mapped[dict[str, int]] = mapped_column(JSONB)
    indicators: Mapped[list[dict[str, str]]] = mapped_column(JSONB)
    coverage_result: Mapped[str]
    coverage_clause_ids: Mapped[list[str]] = mapped_column(ARRAY(Text))
    coverage_reason: Mapped[str]
    excess_applicable: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    rules_version: Mapped[str]
    run_id: Mapped[UUID | None]
    computed_at: Mapped[datetime]


class TriagedClaim(Base):
    """Gold read model: claim, policy and rule results. Holds no workflow status."""

    __tablename__ = "claims_triage_view"

    claim_id: Mapped[str] = mapped_column(primary_key=True)
    policy_no: Mapped[str | None]
    cover_type: Mapped[str | None]
    policy_start: Mapped[date | None]
    policy_end: Mapped[date | None]
    vehicle_registration: Mapped[str | None]
    vehicle_make: Mapped[str | None]
    vehicle_model: Mapped[str | None]
    vehicle_value: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    loss_type: Mapped[str]
    loss_date: Mapped[date]
    reported_at: Mapped[datetime]
    estimated_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    coverage_result: Mapped[str]
    preliminary_route: Mapped[str]
    score: Mapped[int]
    indicator_codes: Mapped[list[str]] = mapped_column(ARRAY(Text))
    sla_due_at: Mapped[datetime]
    rules_version: Mapped[str]
    run_id: Mapped[UUID | None]
    published_at: Mapped[datetime]


class PipelineRun(Base):
    __tablename__ = "pipeline_runs"

    run_id: Mapped[UUID] = mapped_column(primary_key=True)
    params: Mapped[dict] = mapped_column(JSONB)
    params_hash: Mapped[str]
    started_at: Mapped[datetime]
    ended_at: Mapped[datetime | None]
    rows_bronze: Mapped[int | None]
    rows_silver: Mapped[int | None]
    rows_gold: Mapped[int | None]
    checksums: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[str]


class DqResult(Base):
    """One quality check of one run."""

    __tablename__ = "dq_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("pipeline_runs.run_id"))
    check_name: Mapped[str]
    layer: Mapped[str]
    severity: Mapped[str]
    passed: Mapped[bool]
    checked_count: Mapped[int]
    failed_count: Mapped[int]
    sample_ids: Mapped[list[str]] = mapped_column(JSONB)


class AgentRun(Base):
    """One run of the triage agent on one claim."""

    __tablename__ = "agent_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.claim_id"))
    started_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    model_name: Mapped[str]
    status: Mapped[str]
    started_at: Mapped[datetime]
    ended_at: Mapped[datetime | None]
    error: Mapped[str | None]


class AgentStep(Base):
    """One step of a run. The app role can add steps, never change them."""

    __tablename__ = "agent_steps"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("agent_runs.id"))
    step_no: Mapped[int]
    kind: Mapped[str]
    tool_name: Mapped[str | None]
    input: Mapped[dict | None] = mapped_column(JSONB)
    output: Mapped[dict | None] = mapped_column(JSONB)
    error: Mapped[str | None]
    duration_ms: Mapped[int]
    created_at: Mapped[datetime]


class Recommendation(Base):
    """The agent's proposal, and later a team leader's decision on it."""

    __tablename__ = "recommendations"

    id: Mapped[int] = mapped_column(primary_key=True)
    # the proposal: the app role cannot change these columns
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.claim_id"))
    agent_run_id: Mapped[int] = mapped_column(ForeignKey("agent_runs.id"))
    action: Mapped[str]
    proposed_route: Mapped[str | None]
    proposed_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    coverage_result: Mapped[str]
    coverage_statement: Mapped[str]
    reason: Mapped[str]
    citations: Mapped[list[dict[str, str]]] = mapped_column(JSONB)
    next_steps: Mapped[list[str]] = mapped_column(JSONB)
    warnings: Mapped[list[str]] = mapped_column(JSONB)
    created_at: Mapped[datetime]
    # the decision
    status: Mapped[str]
    final_action: Mapped[str | None]
    final_route: Mapped[str | None]
    final_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None]
    decision_reason: Mapped[str | None]


class ClaimPhoto(Base):
    """What the browser reported about a photo. The app role can insert and read only."""

    __tablename__ = "claim_photos"

    id: Mapped[int] = mapped_column(primary_key=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.claim_id"))
    file_name: Mapped[str]
    media_type: Mapped[str]
    size_bytes: Mapped[int]
    sha256: Mapped[str]
    caption: Mapped[str | None]
    added_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    added_at: Mapped[datetime]


class Repairer(Base):
    """Invented reference data from migration 0007. The app role can read only."""

    __tablename__ = "repairers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    work: Mapped[str]
    makes: Mapped[list[str]] = mapped_column(ARRAY(Text))  # empty: all makes
    start_in_days: Mapped[int]


class AuditEntry(Base):
    """Append-only history. The app role can insert and read, never change."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    occurred_at: Mapped[datetime]
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    actor_type: Mapped[str]
    action: Mapped[str]
    entity_type: Mapped[str]
    entity_id: Mapped[str]
    before: Mapped[dict | None] = mapped_column(JSONB)
    after: Mapped[dict | None] = mapped_column(JSONB)
    request_id: Mapped[str | None]
