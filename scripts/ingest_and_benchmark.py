"""Ingest Olist into DuckDB with safe joins, verify reconciliation & benchmark 300 seeded cases."""

from __future__ import annotations

import json
import random
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from source.returnflux.config import load_config
from source.returnflux.olist_mart import OlistMart
from source.returnflux.triage import evaluate_fixed_rule_triage, evaluate_guided_triage


def independent_guided_oracle(case: dict[str, Any]) -> str:
    """Independent spec oracle written separately from triage.py for state verification."""
    st = case["order_status"]
    cond = case["item_condition"]
    days = case["days_since_delivery"]
    late = case["delivery_delay_days"] or 0
    reason = case["reason"]
    brl = case["order_brl"]

    if st in {"canceled", "unavailable"}:
        return "escalated_billing_check"
    if cond == "UNKNOWN":
        return "manual_review"
    grace = late >= 5 and reason in {"damaged_in_transit", "late_delivery", "wrong_item"}
    if days > 30:
        return "guided_grace_review" if (grace and days <= 45) else "out_of_window_closed"
    if cond == "unopened" and brl <= 120.0:
        return "instant_refund_approved"
    if reason in {"damaged_in_transit", "wrong_item"} and late >= 5 and brl <= 120.0:
        return "instant_refund_approved"
    return "merchant_inspection"


def independent_fixed_oracle(case: dict[str, Any]) -> str:
    st = case["order_status"]
    cond = case["item_condition"]
    days = case["days_since_delivery"]
    reason = case["reason"]
    brl = case["order_brl"]
    if st in {"canceled", "unavailable"}:
        return "manual_review"
    if days > 30:
        return "auto_rejected"
    if cond == "UNKNOWN" or brl > 120.0 or reason == "missing_parts":
        return "manual_review"
    return "auto_approved"


def main() -> None:
    cfg = load_config(ROOT / "config" / "default.yaml")
    mart = OlistMart(ROOT / "artifacts" / "returnflux.duckdb")
    audit = mart.ingest_raw_csvs(ROOT / "data" / "raw")

    segments = mart.get_friction_segments()
    top_cats = mart.get_top_friction_categories(limit=12)

    # Observational Spearman correlation between delivery_delay_days and review_score on delivered orders
    with duckdb.connect(str(mart.db_path)) as conn:
        corr_df = conn.execute(
            "SELECT delivery_delay_days, review_score FROM order_facts WHERE order_status='delivered' AND delivery_delay_days IS NOT NULL AND review_score IS NOT NULL"
        ).fetchdf()
    rho, pval = spearmanr(corr_df["delivery_delay_days"], corr_df["review_score"])

    # Build 300 seeded return cases using sampled Olist orders & independent policy labels
    rng = random.Random(cfg.seed)
    sampled_orders = mart.sample_orders(limit=300, seed=cfg.seed)
    reasons = ["damaged_in_transit", "wrong_item", "late_delivery", "unopened_changed_mind", "missing_parts"]
    conditions = ["unopened", "opened_good", "damaged", "UNKNOWN"]

    seeded_cases: list[dict[str, Any]] = []
    for i, ord_row in enumerate(sampled_orders[:300]):
        case = {
            "case_id": f"rf-seed-{i + 1:03d}",
            "order_id": ord_row["order_id"],
            "order_status": ord_row["order_status"],
            "order_brl": round(float(ord_row["order_items_total_brl"]), 2),
            "delivery_delay_days": int(ord_row["delivery_delay_days"]) if ord_row["delivery_delay_days"] is not None else None,
            "days_since_delivery": rng.choice([3, 7, 14, 25, 34, 42, 60]),
            "reason": rng.choice(reasons),
            "item_condition": rng.choice(conditions),
        }
        case["expected_fixed_state"] = independent_fixed_oracle(case)
        case["expected_guided_state"] = independent_guided_oracle(case)
        seeded_cases.append(case)

    eval_dir = ROOT / "data" / "eval"
    eval_dir.mkdir(parents=True, exist_ok=True)
    (eval_dir / "seeded_returns_300.json").write_text(json.dumps(seeded_cases, indent=2), encoding="utf-8")

    # Compare Fixed-Rule vs Guided Triage across 300 seeded scenarios
    fixed_hits, guided_hits = 0, 0
    fixed_counts: dict[str, int] = {}
    guided_counts: dict[str, int] = {}
    lats_ms: list[float] = []

    for case in seeded_cases:
        t0 = time.perf_counter()
        f_out = evaluate_fixed_rule_triage(
            order_status=case["order_status"],
            order_brl=case["order_brl"],
            days_since_delivery=case["days_since_delivery"],
            delivery_delay_days=case["delivery_delay_days"],
            reason=case["reason"],
            item_condition=case["item_condition"],
            window_days=cfg.policy.standard_return_window_days,
            auto_refund_cap_brl=cfg.policy.low_value_auto_refund_threshold_brl,
        )
        g_out = evaluate_guided_triage(
            order_status=case["order_status"],
            order_brl=case["order_brl"],
            days_since_delivery=case["days_since_delivery"],
            delivery_delay_days=case["delivery_delay_days"],
            reason=case["reason"],
            item_condition=case["item_condition"],
            window_days=cfg.policy.standard_return_window_days,
            auto_refund_cap_brl=cfg.policy.low_value_auto_refund_threshold_brl,
            late_waive_days=cfg.policy.late_delivery_auto_waive_days,
        )
        lats_ms.append((time.perf_counter() - t0) * 1000.0)
        fixed_hits += int(f_out["routing_state"] == case["expected_fixed_state"])
        guided_hits += int(g_out["routing_state"] == case["expected_guided_state"])
        fixed_counts[f_out["routing_state"]] = fixed_counts.get(f_out["routing_state"], 0) + 1
        guided_counts[g_out["routing_state"]] = guided_counts.get(g_out["routing_state"], 0) + 1

    # Save empirical artifacts for API/UI
    art_dir = ROOT / "artifacts"
    (art_dir / "olist_segments.json").write_text(json.dumps({"segments": segments, "top_categories": top_cats}, indent=2), encoding="utf-8")

    # Data card
    card = f"""# ReturnFlux v2 Data Card — Olist Brazilian E-Commerce Dataset

## Source, License & Boundary Disclaimer
- **Dataset**: {cfg.dataset.name}
- **URL**: {cfg.dataset.url}
- **License**: `{cfg.dataset.license}`
- **ZIP SHA-256**: `{audit['zip_sha256']}`
- **Safe-Join Reconciliation**: Pre-aggregated `order_items` & `order_payments` to `1:1` `order_id` before joining `orders` and `order_reviews`.
  - Orders Row Diff vs Raw: `{audit['order_row_diff']}` (`{audit['mart_orders_count']:,}` orders)
  - Order Items Total BRL Diff: `{audit['items_reconciliation_diff_brl']:.4f} R$` (`R$ {audit['mart_items_sum_brl']:,.2f}`)
  - Order Payments Total BRL Diff: `{audit['payments_reconciliation_diff_brl']:.4f} R$` (`R$ {audit['mart_payments_sum_brl']:,.2f}`)
- **Delivered Orders Late Rate**: `{audit['late_delivery_rate']:.2%}` (`{audit['late_delivered_orders_count']:,}` / `{audit['delivered_orders_count']:,}`)
- **IMPORTANT GROUND TRUTH LIMIT**: Olist does **not** contain true return requests, damage evidence, or fraud dispositions; all return/refund workflows operate as explicitly labeled seeded simulations (`SIMULATED_RETURN_WORKFLOW`).
"""
    rep_dir = ROOT / "reports"
    rep_dir.mkdir(parents=True, exist_ok=True)
    (rep_dir / "data_card.md").write_text(card, encoding="utf-8")

    bench: dict[str, Any] = {
        "generated_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "reconciliation": audit,
        "olist_descriptive_correlation": {
            "delivered_orders_with_review": len(corr_df),
            "spearman_delay_vs_review": round(float(rho), 4),
            "spearman_p_value": float(pval),
            "segments": segments,
        },
        "seeded_replay_300": {
            "cases_evaluated": len(seeded_cases),
            "fixed_rule_routing_accuracy": round(fixed_hits / len(seeded_cases), 4),
            "guided_flow_routing_accuracy": round(guided_hits / len(seeded_cases), 4),
            "fixed_state_breakdown": fixed_counts,
            "guided_state_breakdown": guided_counts,
            "triage_p50_ms": round(float(np.percentile(lats_ms, 50)), 4),
            "triage_p95_ms": round(float(np.percentile(lats_ms, 95)), 4),
        },
        "human_usability_studies_conducted": 0,
        "limitations": [
            "Olist provides delivery and review scores only; true product return reasons, courier damage claims, and fraud labels do not exist in the source dataset.",
            "300 seeded return cases validate deterministic state-machine conformance against independent rules and do not claim live conversion or retention lift.",
            "Zero human usability sessions were conducted (protocol only at docs/usability_scenarios.md).",
        ],
    }
    (rep_dir / "benchmark.json").write_text(json.dumps(bench, indent=2), encoding="utf-8")

    seg_rows = "\n".join(
        f"| `{s['delivery_segment']}` | `{s['order_count']:,}` | `R$ {s['avg_order_brl']:.2f}` | `{s['avg_review_score']:.3f}` | `{s['low_review_share']:.2%}` |"
        for s in segments
    )
    md = f"""# ReturnFlux v2 Benchmark & Olist Friction Report

- **Source Reconciliation**: `{audit['mart_orders_count']:,}` orders (`diff={audit['order_row_diff']}`), Items Total=`R$ {audit['mart_items_sum_brl']:,.2f}` (`diff={audit['items_reconciliation_diff_brl']:.4f}`), Payments Total=`R$ {audit['mart_payments_sum_brl']:,.2f}` (`diff={audit['payments_reconciliation_diff_brl']:.4f}`)
- **Observational Correlation (Non-Causal)**: `Spearman r = {rho:.4f}` (`p = {pval:.2e}`, `N={len(corr_df):,}`) between carrier delay days and 1–5 review score

## Olist Delivery Segment Descriptive Breakdown

| Segment | Orders | Avg Value | Mean Review (1-5) | Low Review Share (1-2★) |
|---|---:|---:|---:|---:|
{seg_rows}

## 300-Case Return Workflow Routing Benchmark (`SIMULATED_RETURN_WORKFLOW`)
- **Fixed-Rule Routing Accuracy vs Spec**: `{fixed_hits}/300` (`{fixed_hits/300:.4f}`) — breakdown `{fixed_counts}`
- **Guided Flow Routing Accuracy vs Spec**: `{guided_hits}/300` (`{guided_hits/300:.4f}`) — breakdown `{guided_counts}`
- **Triage Task Latency**: `p50={bench['seeded_replay_300']['triage_p50_ms']:.4f} ms`, `p95={bench['seeded_replay_300']['triage_p95_ms']:.4f} ms`
- **Human Usability Sessions Conducted**: `0` (`docs/usability_scenarios.md` unexecuted blueprint only)
"""
    (rep_dir / "benchmark.md").write_text(md, encoding="utf-8")
    print(f"Benchmark complete -> Reconciliation diff={audit['items_reconciliation_diff_brl']}, Spearman r={rho:.4f}, Guided accuracy={guided_hits}/300")


if __name__ == "__main__":
    main()
