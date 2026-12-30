"""SQLite operational persistence for return workflows, idempotency & merchant disposition."""

from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class ReturnOpsStorage:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS return_cases (
                    return_id TEXT PRIMARY KEY,
                    idempotency_key TEXT UNIQUE NOT NULL,
                    order_id TEXT NOT NULL,
                    flow_mode TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    item_condition TEXT NOT NULL,
                    days_since_delivery INTEGER NOT NULL,
                    delivery_delay_days INTEGER,
                    order_brl REAL NOT NULL,
                    routing_state TEXT NOT NULL,
                    recommended_disposition TEXT NOT NULL,
                    final_disposition TEXT,
                    refund_status TEXT NOT NULL,
                    simulated_refund_brl REAL NOT NULL,
                    reason_detail TEXT NOT NULL,
                    reviewer TEXT,
                    note TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS support_escalations (
                    ticket_id TEXT PRIMARY KEY,
                    return_id TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    description TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS ops_events (
                    event_id TEXT PRIMARY KEY,
                    event_name TEXT NOT NULL,
                    actor_role TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def create_return(
        self,
        idempotency_key: str,
        order_id: str,
        flow_mode: str,
        reason: str,
        item_condition: str,
        days_since_delivery: int,
        delivery_delay_days: int | None,
        order_brl: float,
        triage: dict[str, Any],
        note: str = "",
    ) -> tuple[dict[str, Any], bool]:
        now = utc_now_iso()
        with self._connect() as conn:
            dup = conn.execute(
                "SELECT * FROM return_cases WHERE idempotency_key = ?", (idempotency_key,)
            ).fetchone()
            if dup:
                return dict(dup), False

            rid = f"ret-{uuid.uuid4().hex[:10]}"
            auto_refunded = triage["routing_state"] in {"instant_refund_approved", "auto_approved"}
            refund_status = "refunded_mock" if auto_refunded else "pending"
            conn.execute(
                """
                INSERT INTO return_cases (
                    return_id, idempotency_key, order_id, flow_mode, reason, item_condition,
                    days_since_delivery, delivery_delay_days, order_brl, routing_state,
                    recommended_disposition, final_disposition, refund_status, simulated_refund_brl,
                    reason_detail, note, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rid,
                    idempotency_key,
                    order_id,
                    flow_mode,
                    reason,
                    item_condition,
                    days_since_delivery,
                    delivery_delay_days,
                    order_brl,
                    triage["routing_state"],
                    triage["recommended_disposition"],
                    triage["recommended_disposition"] if auto_refunded else None,
                    refund_status,
                    triage["simulated_refund_brl"],
                    triage["reason_detail"],
                    note,
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM return_cases WHERE return_id = ?", (rid,)).fetchone()
        return dict(row), True

    def review_restock(
        self,
        return_id: str,
        disposition: str,
        reviewer: str,
        approve_refund: bool,
        note: str,
    ) -> tuple[dict[str, Any] | None, str | None]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM return_cases WHERE return_id = ?", (return_id,)).fetchone()
            if not row:
                return None, "NOT_FOUND"
            if row["refund_status"] == "refunded_mock" and approve_refund:
                return dict(row), "ALREADY_REFUNDED"
            new_refund_status = "refunded_mock" if approve_refund else "closed_no_refund"
            refund_amt = float(row["order_brl"]) if approve_refund else 0.0
            now = utc_now_iso()
            conn.execute(
                """
                UPDATE return_cases
                SET final_disposition=?, refund_status=?, simulated_refund_brl=?, reviewer=?, note=?, updated_at=?
                WHERE return_id=?
                """,
                (disposition, new_refund_status, refund_amt, reviewer, note, now, return_id),
            )
            updated = conn.execute("SELECT * FROM return_cases WHERE return_id = ?", (return_id,)).fetchone()
        return dict(updated), None

    def list_returns(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM return_cases ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]

    def escalate_support(self, return_id: str, priority: str, description: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            exists = conn.execute("SELECT return_id FROM return_cases WHERE return_id = ?", (return_id,)).fetchone()
            if not exists:
                return None
            tid = f"esc-{uuid.uuid4().hex[:10]}"
            now = utc_now_iso()
            conn.execute(
                "INSERT INTO support_escalations (ticket_id, return_id, priority, description, status, created_at) VALUES (?, ?, ?, ?, 'open', ?)",
                (tid, return_id, priority, description, now),
            )
            row = conn.execute("SELECT * FROM support_escalations WHERE ticket_id = ?", (tid,)).fetchone()
        return dict(row)

    def list_escalations(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM support_escalations ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]

    def log_event(self, event_name: str, actor_role: str, payload: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO ops_events (event_id, event_name, actor_role, payload_json, created_at) VALUES (?, ?, ?, ?, ?)",
                (f"rev-{uuid.uuid4().hex[:10]}", event_name, actor_role, json.dumps(payload), utc_now_iso()),
            )
