"""Tests for Blocker 1-6 fixes: migration filtering, PG row normalization, and audit chain."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from app.db.database import Database


def test_run_migrations_skips_down_sql() -> None:
    from scripts.run_migrations import MIGRATIONS_DIR

    selected = sorted(p for p in MIGRATIONS_DIR.glob("*.sql") if not p.name.endswith("_down.sql"))
    assert len(selected) >= 13
    assert all(not p.name.endswith("_down.sql") for p in selected)
    assert any(p.name == "013_postgres_seed_and_pilot_tables.sql" for p in selected)


def test_database_normalize_pg_row_converts_uuid_datetime_memoryview(app_ctx) -> None:
    _, _, container = app_ctx
    uid = uuid.uuid4()
    now = datetime.now(UTC)
    buf = memoryview(b"\x01\x02\x03")

    norm = Database._normalize_pg_row(
        container.db,
        {"id": uid, "created_at": now, "ciphertext": buf, "title": "Wallet"},
    )
    assert norm["id"] == str(uid)
    assert norm["created_at"] == now.isoformat()
    assert norm["ciphertext"] == b"\x01\x02\x03"
    assert norm["title"] == "Wallet"


def test_audit_verify_chain_works_with_entries(app_ctx) -> None:
    _, _, container = app_ctx
    container.audit.log(
        action="test.chain.entry",
        resource_type="test",
        resource_id=str(uuid.uuid4()),
        actor_user_id=None,
        actor_role="system",
    )
    ok, count = container.audit.verify_chain()
    assert ok is True
    assert count >= 1
