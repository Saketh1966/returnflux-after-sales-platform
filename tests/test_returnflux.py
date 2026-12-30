"""Unit & integration tests for ReturnFlux v2 reconciliation, routing, idempotency & RBAC."""

from __future__ import annotations

import json
import os
from pathlib import Path

from fastapi.testclient import TestClient

from source.returnflux.storage import ReturnOpsStorage
from source.returnflux.triage import evaluate_fixed_rule_triage, evaluate_guided_triage


def test_triage_guided_vs_fixed_and_unknown_guard() -> None:
    # Carrier 10 days late & 36 days post delivery -> fixed_rule auto-rejects, guided grants grace review!
    fixed = evaluate_fixed_rule_triage("delivered", 95.0, 36, 10, "damaged_in_transit", "damaged")
    guided = evaluate_guided_triage("delivered", 95.0, 36, 10, "damaged_in_transit", "damaged")
    assert fixed["routing_state"] == "auto_rejected"
    assert guided["routing_state"] == "guided_grace_review"

    # Missing condition UNKNOWN must NEVER auto-refund!
    unk = evaluate_guided_triage("delivered", 50.0, 5, 0, "unopened_changed_mind", "UNKNOWN")
    assert unk["routing_state"] == "manual_review"
    assert unk["simulated_refund_brl"] == 0.0


def test_olist_reconciliation_and_api_rbac(tmp_path: Path) -> None:
    bench_p = Path("reports/benchmark.json")
    assert bench_p.exists()
    bench = json.loads(bench_p.read_text(encoding="utf-8"))
    assert bench["reconciliation"]["order_row_diff"] == 0
    assert abs(bench["reconciliation"]["items_reconciliation_diff_brl"]) < 0.01
    assert bench["seeded_replay_300"]["guided_flow_routing_accuracy"] == 1.0

    ops_db = tmp_path / "ops.db"
    os.environ["RETURNFLUX_SQLITE_PATH"] = str(ops_db)

    from source.returnflux import api as api_mod

    api_mod.state.ops = ReturnOpsStorage(ops_db)

    with TestClient(api_mod.app) as client:
        samples = client.get("/api/orders/sample?limit=2").json()["orders"]
        oid = samples[0]["order_id"]

        # Idempotent return creation
        payload = {
            "order_id": oid,
            "reason": "wrong_item",
            "item_condition": "opened_good",
            "days_since_delivery": 8,
            "flow_mode": "guided",
            "idempotency_key": "rf-idem-1",
        }
        r1 = client.post("/api/returns", json=payload)
        r2 = client.post("/api/returns", json=payload)
        assert r1.status_code == 200 and r1.json()["created"] is True
        assert r2.status_code == 200 and r2.json()["created"] is False
        rid = r1.json()["return_case"]["return_id"]

        # Customer CANNOT trigger merchant restock/refund -> 403
        r_forbid = client.post(
            f"/api/returns/{rid}/restock",
            json={"disposition": "restock_grade_a", "reviewer": "Customer", "approve_simulated_refund": True},
            headers={"X-User-Role": "customer"},
        )
        assert r_forbid.status_code == 403

        # Merchant approves restock + simulated refund -> subsequent refund returns 409 Conflict
        r_ok = client.post(
            f"/api/returns/{rid}/restock",
            json={"disposition": "refurbish_check", "reviewer": "OpsLead", "approve_simulated_refund": True},
            headers={"X-User-Role": "merchant"},
        )
        assert r_ok.status_code == 200 and r_ok.json()["return_case"]["refund_status"] == "refunded_mock"

        r_dup_refund = client.post(
            f"/api/returns/{rid}/restock",
            json={"disposition": "refurbish_check", "reviewer": "OpsLead", "approve_simulated_refund": True},
            headers={"X-User-Role": "merchant"},
        )
        assert r_dup_refund.status_code == 409
