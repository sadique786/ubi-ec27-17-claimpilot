"""Seed script behaviour and ORM-vs-schema drift (M1.4 AC 7 and 8)."""

import pytest
from sqlalchemy import Numeric

from backend.app.db.models import Base
from backend.app.security import verify_password
from backend.seed.seed_users import seed
from tests.api.conftest import PASSWORDS

pytestmark = pytest.mark.db


def test_seed_is_idempotent(prepared_db, monkeypatch) -> None:
    monkeypatch.setenv("SEED_HANDLER_PASSWORD", "a-different-password")
    monkeypatch.setenv("SEED_TEAM_LEADER_PASSWORD", "another-different-one")
    assert seed(prepared_db.sqlalchemy_url("claimpilot_owner")) == []
    with prepared_db.connect("admin") as conn:
        rows = conn.execute(
            "SELECT username, password_hash FROM users WHERE username IN ('handler1','teamlead1')"
        ).fetchall()
    assert len(rows) == 2
    # existing passwords were not silently reset
    for username, password_hash in rows:
        assert verify_password(PASSWORDS[username], password_hash)


@pytest.mark.parametrize("value", ["", "change-me", "short"])
def test_seed_refuses_missing_or_weak_passwords(prepared_db, monkeypatch, value) -> None:
    monkeypatch.setenv("SEED_HANDLER_PASSWORD", value)
    monkeypatch.setenv("SEED_TEAM_LEADER_PASSWORD", "long-enough-password")
    with pytest.raises(RuntimeError, match="SEED_HANDLER_PASSWORD"):
        seed(prepared_db.sqlalchemy_url("claimpilot_owner"))


def test_seed_refuses_any_role_but_owner(prepared_db, monkeypatch) -> None:
    monkeypatch.setenv("SEED_HANDLER_PASSWORD", "long-enough-password")
    monkeypatch.setenv("SEED_TEAM_LEADER_PASSWORD", "long-enough-password")
    with pytest.raises(PermissionError, match="claimpilot_owner"):
        seed(prepared_db.sqlalchemy_url("claimpilot_app"))


def test_orm_mappings_match_the_migrated_schema(prepared_db) -> None:
    with prepared_db.connect("admin") as conn:
        for table in Base.metadata.sorted_tables:
            db_columns = {
                name: (nullable == "YES", data_type, scale)
                for name, nullable, data_type, scale in conn.execute(
                    "SELECT column_name, is_nullable, data_type, numeric_scale"
                    " FROM information_schema.columns WHERE table_name = %s",
                    (table.name,),
                ).fetchall()
            }
            assert set(table.columns.keys()) == set(db_columns), table.name
            for column in table.columns:
                nullable, data_type, scale = db_columns[column.name]
                assert column.nullable == nullable, f"{table.name}.{column.name} nullability"
                if isinstance(column.type, Numeric):
                    assert (data_type, scale) == ("numeric", column.type.scale), column.name
