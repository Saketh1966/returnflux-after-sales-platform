# Product Requirements Document (PRD) — ReturnFlux v2

## 1. Purpose & Honest Data Boundaries
ReturnFlux v2 is an **After-Sales Return, Refund & Triage Experience** built cleanly in a dedicated platform repository (`returnflux-after-sales-platform`), completely independent of `returnflux-kestra`. It uses real-world Brazilian e-commerce fulfillment and customer review records from **Olist** (`CC BY-NC-SA 4.0`) to quantify delivery friction and drive a guided post-purchase return triage flow.

### Explicit Non-Goals & Ground Truth Limits
- **No Real Fraud Labels or Live Payment Refunds**: Olist public data does **not** include ground-truth return requests, damaged item photos, or fraud dispositions. All return/refund/restock actions are strictly **seeded simulations (`SIMULATED_RETURN_WORKFLOW`)**.
- **Safe Key Aggregation Before Joins**: Order items and order payments are pre-aggregated to `order_id` grain inside DuckDB before joining to `orders` and `order_reviews`, preventing many-to-many revenue/review double-counting.
- **Descriptive Correlation Only**: Late-delivery vs review-score segments compare observational incidence across segments and make **zero causal claims**.

## 2. Guided Triage vs Fixed-Rule Workflow Comparison
- **Fixed-Rule Legacy Baseline**: Rejects out-of-window (`>30d`) returns outright and pushes all high-value (`>R$120`) or missing-info orders blindly into manual review escalation, yielding excessive manual tickets when late carrier delivery drove the complaint.
- **Guided Context-Aware Flow**: Checks Olist carrier late-delivery grace extension (`>=5 days late`), verifies item/condition prerequisites cleanly (marking missing evidence `MANUAL_REVIEW`), prevents duplicate return requests via `idempotency_key`, selects simulated restock grade (`restock_grade_a` / `refurbish_check` / `liquidate_or_waive`), and triggers instant mock refund ONLY inside bounded low-risk thresholds.
