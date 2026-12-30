# Consented Usability Scenarios — ReturnFlux v2

> **Important Attribution Note**: **Zero live customer or merchant interviews were conducted** during this build. The scenarios below form the unexecuted usability protocol; no human participant findings are claimed.

## Proposed Usability Walkthrough (5 Tasks)
1. **Order Tracking & Safe-Key Provenance**: Look up a real Olist order (`order_id`), verify multi-item summed value & delivery variance vs estimated arrival date.
2. **Duplicate Return Guard**: Submit a `damaged_in_transit` request twice with the same `idempotency_key` and confirm single return creation (`created=false`).
3. **Guided Triage vs Fixed-Rule Behavior**: Compare a >30d window late-delivered order under fixed-rule (`auto_rejected`) vs guided grace extension (`escalated_review`).
4. **Restocking Disposition & RBAC**: Attempt a merchant restocking inspection as `customer` (verify `403 Forbidden`), then approve `restock_grade_a` + simulated refund as `merchant`.
5. **Merchant Friction Slice Review**: Inspect Olist descriptive late-delivery vs 1–2 star review chart and simulated triage breakdown without assuming causal impact.
