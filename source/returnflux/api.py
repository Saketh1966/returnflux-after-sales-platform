"""FastAPI backend for ReturnFlux v2 E-Commerce After-Sales Experience."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

import plotly
from fastapi import FastAPI, Header, HTTPException, Response
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from source.returnflux.config import get_project_root, load_config
from source.returnflux.olist_mart import OlistMart
from source.returnflux.schemas import EscalateSupportRequest, RestockReviewRequest, ReturnSubmitRequest
from source.returnflux.storage import ReturnOpsStorage
from source.returnflux.triage import evaluate_fixed_rule_triage, evaluate_guided_triage

ROOT = get_project_root()


class AppState:
    def __init__(self) -> None:
        self.root = ROOT
        self.config = load_config()
        duck_override = os.getenv("RETURNFLUX_DB_PATH")
        ops_override = os.getenv("RETURNFLUX_SQLITE_PATH")
        self.mart = OlistMart(Path(duck_override) if duck_override else (self.root / "artifacts" / "returnflux.duckdb"))
        self.ops = ReturnOpsStorage(Path(ops_override) if ops_override else (self.root / "artifacts" / "returnflux_ops.db"))


state = AppState()

app = FastAPI(
    title="ReturnFlux v2 — E-Commerce After-Sales Platform",
    description=(
        "After-sales return triage, Olist friction intelligence, simulated refund & restock workflow. "
        "All returns, refunds, and restocking decisions are simulated only."
    ),
    version="2.0.0",
)

frontend_dir = ROOT / "frontend"
if (frontend_dir / "static").exists():
    app.mount("/static", StaticFiles(directory=str(frontend_dir / "static")), name="static")


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    p = frontend_dir / "index.html"
    return HTMLResponse(p.read_text(encoding="utf-8"))


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    return Response(status_code=204)


@app.get("/assets/plotly.min.js", include_in_schema=False)
def plotly_js() -> FileResponse:
    p = Path(plotly.__file__).resolve().parent / "package_data" / "plotly.min.js"
    return FileResponse(p, media_type="application/javascript")


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "mode": "SIMULATED_RETURN_WORKFLOW",
        "dataset": state.config.dataset.name,
        "license": state.config.dataset.license,
    }


@app.get("/api/summary")
def summary() -> dict[str, Any]:
    bench_p = state.root / "reports" / "benchmark.json"
    bench = json.loads(bench_p.read_text(encoding="utf-8")) if bench_p.exists() else {}
    seg_p = state.root / "artifacts" / "olist_segments.json"
    segs = json.loads(seg_p.read_text(encoding="utf-8")) if seg_p.exists() else {}
    returns = state.ops.list_returns()
    tickets = state.ops.list_escalations()
    return {
        "returns_count": len(returns),
        "escalations_count": len(tickets),
        "benchmark": bench,
        "olist_friction": segs,
    }


@app.get("/api/orders/sample")
def sample_orders(limit: int = 12) -> dict[str, Any]:
    rows = state.mart.sample_orders(limit=min(limit, 50), seed=state.config.seed)
    return {"count": len(rows), "orders": rows}


@app.get("/api/orders/{order_id}")
def lookup_order(order_id: str) -> dict[str, Any]:
    rec = state.mart.lookup_order(order_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"Order '{order_id}' not found in Olist dataset")
    state.ops.log_event("order_lookup_viewed", "customer", {"order_id": order_id})
    return {"order": rec}


@app.post("/api/returns")
def submit_return(req: ReturnSubmitRequest) -> dict[str, Any]:
    t0 = time.perf_counter()
    order = state.mart.lookup_order(req.order_id)
    if order is None:
        raise HTTPException(status_code=404, detail=f"Order '{req.order_id}' not found")

    order_brl = float(order.get("order_items_total_brl") or 0.0)
    delay = order.get("delivery_delay_days")
    delay_int = int(delay) if delay is not None else None
    st = str(order.get("order_status") or "delivered")

    if req.flow_mode == "fixed_rule":
        triage = evaluate_fixed_rule_triage(
            order_status=st,
            order_brl=order_brl,
            days_since_delivery=req.days_since_delivery,
            delivery_delay_days=delay_int,
            reason=req.reason,
            item_condition=req.item_condition,
            window_days=state.config.policy.standard_return_window_days,
            auto_refund_cap_brl=state.config.policy.low_value_auto_refund_threshold_brl,
        )
    else:
        triage = evaluate_guided_triage(
            order_status=st,
            order_brl=order_brl,
            days_since_delivery=req.days_since_delivery,
            delivery_delay_days=delay_int,
            reason=req.reason,
            item_condition=req.item_condition,
            window_days=state.config.policy.standard_return_window_days,
            auto_refund_cap_brl=state.config.policy.low_value_auto_refund_threshold_brl,
            late_waive_days=state.config.policy.late_delivery_auto_waive_days,
        )

    rec, created = state.ops.create_return(
        idempotency_key=req.idempotency_key,
        order_id=req.order_id,
        flow_mode=req.flow_mode,
        reason=req.reason,
        item_condition=req.item_condition,
        days_since_delivery=req.days_since_delivery,
        delivery_delay_days=delay_int,
        order_brl=order_brl,
        triage=triage,
        note=req.note,
    )
    state.ops.log_event(
        "return_issue_submitted",
        "customer",
        {"return_id": rec["return_id"], "created": created, "routing_state": rec["routing_state"]},
    )
    return {
        "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "created": created,
        "return_case": rec,
    }


@app.get("/api/returns")
def list_returns() -> dict[str, Any]:
    rows = state.ops.list_returns()
    return {"count": len(rows), "returns": rows}


@app.post("/api/returns/{return_id}/restock")
def restock_review(
    return_id: str,
    req: RestockReviewRequest,
    x_user_role: str = Header(default="customer"),
) -> dict[str, Any]:
    if x_user_role.lower() != "merchant":
        raise HTTPException(status_code=403, detail="Merchant role required to log restock decision & simulated refund.")
    updated, err = state.ops.review_restock(
        return_id=return_id,
        disposition=req.disposition,
        reviewer=req.reviewer,
        approve_refund=req.approve_simulated_refund,
        note=req.note,
    )
    if err == "NOT_FOUND":
        raise HTTPException(status_code=404, detail=f"Return '{return_id}' not found")
    if err == "ALREADY_REFUNDED":
        raise HTTPException(status_code=409, detail="Simulated refund already completed for this return case.")
    state.ops.log_event("restock_decision_logged", "merchant", {"return_id": return_id, "disposition": req.disposition})
    return {"return_case": updated}


@app.post("/api/support")
def escalate_support(req: EscalateSupportRequest) -> dict[str, Any]:
    t = state.ops.escalate_support(req.return_id, req.priority, req.description)
    if t is None:
        raise HTTPException(status_code=404, detail=f"Return '{req.return_id}' not found")
    state.ops.log_event("support_escalated", "customer", {"ticket_id": t["ticket_id"]})
    return {"ticket": t}


@app.get("/api/support")
def list_support() -> dict[str, Any]:
    items = state.ops.list_escalations()
    return {"count": len(items), "tickets": items}
