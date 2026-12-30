# Event Taxonomy — ReturnFlux v2

| Event Name | Actor Role | Required Properties | Integrity / Privacy Rule |
|---|---|---|---|
| `order_lookup_viewed` | `customer`/`merchant` | `order_id`, `delivery_delay_days`, `review_score` | Masked customer zip/state only; zero real PII |
| `return_issue_submitted` | `customer` | `return_id`, `idempotency_key`, `order_id`, `reason_code`, `flow_mode` | Repeated `idempotency_key` returns `created=false` with zero duplicate refund |
| `eligibility_routed` | `system` | `return_id`, `routing_state`, `reason_codes` | Separate rule verification vs simulation state; missing condition -> `manual_review` |
| `restock_decision_logged` | `merchant` | `return_id`, `disposition` (`restock_grade_a` / `refurbish_check` / `dispose`), `reviewer` | Requires `merchant` role (`403` for `customer`) |
| `refund_simulated` | `merchant`/`system` | `return_id`, `refund_brl`, `simulated_only=true` | Blocked (`409`) if already refunded or closed |
| `support_escalated` | `customer`/`merchant` | `return_id`, `ticket_id`, `priority` | Triggered only on overdue carrier delay, mismatch, or dispute |
