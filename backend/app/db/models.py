"""ORM mappings of tables that Alembic creates.

These classes only describe existing tables so queries can be written in Python.
They never create or alter anything (ER-B): Base.metadata.create_all is never called.
tests/api/test_models_match_schema.py fails if a mapping drifts from the migrated schema.
Only tables the backend uses so far are mapped.
"""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import ForeignKey, Numeric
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
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime | None]
    version: Mapped[int]
