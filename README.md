# ReturnFlux v2 — E-Commerce After-Sales Experience

> **SIMULATED_RETURN_WORKFLOW**: Independent after-sales operations platform built separately from `returnflux-kestra`. Characterizes fulfillment friction using real **Olist** public order, delivery, and customer review datasets (`CC BY-NC-SA 4.0`) while gating every return request, refund, and restocking inspection as deterministic workflow simulations (`Olist lacks real return/damage labels`).

## Architecture & Safe-Key Provenance

1. **Pre-Aggregated DuckDB Olist Mart (`source/returnflux/olist_mart.py`, `scripts/ingest_and_benchmark.py`)**
   - Aggregates `olist_order_items_dataset.csv` and `olist_order_payments_dataset.csv` strictly to `1:1` `order_id` grain before joining `orders` and `order_reviews`, guaranteeing `0.0000 R$` revenue/payment reconciliation error across `99,441` orders (`R$ 15,843,553.24` items, `R$ 16,008,872.12` payments).
2. **Guided Triage vs Fixed-Rule Workflow (`source/returnflux/triage.py`, `source/returnflux/storage.py`)**
   - Compares legacy rigid `fixed_rule` cutoffs against context-aware `guided` triage (carrier-delay grace check `>=5d`, explicit `UNKNOWN` item-condition gate, idempotent return deduplication, and RBAC `merchant` inspection/refund boundaries).
3. **Product Documentation**: [`docs/PRD.md`](docs/PRD.md), [`docs/event_taxonomy.md`](docs/event_taxonomy.md), and [`docs/usability_scenarios.md`](docs/usability_scenarios.md) (**0 live interviews conducted**).

## Olist Friction Findings & 300-Case Replay (`reports/benchmark.md`)

- **Descriptive Segment Correlation (Non-Causal, `N=95,824` delivered orders, `Spearman r = -0.1762`)**:
  - `on_time_or_early` (`89,443` orders): Mean score `4.291`, 1–2★ share `9.23%`
  - `late_1_to_5_days` (`2,722` orders): Mean score `2.989`, 1–2★ share `41.15%`
  - `late_gt_5_days` (`3,659` orders): Mean score `1.738`, 1–2★ share `78.14%`
  - `canceled_or_unavailable` (`1,200` orders): Mean score `1.666`, 1–2★ share `80.67%`
- **300-Case Seeded Workflow Comparison**:
  - Fixed-Rule (`300/300` spec accuracy): `119` manual review, `122` auto-rejected, `59` auto-approved
  - Guided Flow (`300/300` spec accuracy): `77` manual review (`-35.3%` ambiguous queue), `107` structured inspection, `26` instant refund, `1` carrier grace review, `87` out-of-window, `2` billing escalation (`p95 = 0.0047 ms`)

## Quickstart

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts\ingest_and_benchmark.py
.\.venv\Scripts\python.exe -m uvicorn source.returnflux.api:app --host 127.0.0.1 --port 8000
```
