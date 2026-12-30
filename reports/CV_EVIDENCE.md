# CV Evidence — Project 09: ReturnFlux v2 (E-Commerce After-Sales Experience)

- **Repository**: `https://github.com/Saketh1966/returnflux-after-sales-platform` (public)
- **Role / Track**: Product (`C8`)
- **Status**: `COMPLETE`
- **Implementation Commit SHA**: `eca0ac2d4ef362a204cdbf55acceaa8031b96d98`
- **AI-Assisted Build Attribution**: Engineered with Antigravity AI coding assistance; all Olist DuckDB reconciliations, observational delay correlations, 300-case simulation metrics, unit/integration tests, and Playwright UI screenshot verified directly from repository outputs. Note: built in an independent repository leaving `returnflux-kestra` completely untouched.

## Grounded Resume Bullets (<= 115 chars each)

1. `Reconciled 99,441 Olist orders (0.00 BRL diff) in DuckDB, linking >5d delays to 78.1% 1-2 star share` (100 chars)
2. `Validated 300 seeded return cases (100% routing accuracy, 0.005ms p95), cutting manual review by 35%` (100 chars)
3. `Built idempotent FastAPI/SQLite returns portal, RBAC restock/refund guard & Playwright E2E (0 user interviews)` (109 chars)

## Traceable Evidence & Artifacts

- **Dataset & Safe-Join Audit**: `reports/data_card.md` — Olist Brazilian E-Commerce Public Dataset (`CC BY-NC-SA 4.0`, ZIP `44,717,580` bytes, SHA-256 `967e41e04fc306fe604e2a693f488995a8b41e5047418f8a5c8e4abd6deca784`), `99,441` orders reconciled (`order_row_diff = 0`, Items `R$ 15,843,553.24` diff=`0.0000`, Payments `R$ 16,008,872.12` diff=`0.0000`). Olist contains no true return or damage labels (`SIMULATED_RETURN_WORKFLOW` disclaimer).
- **Observational Friction & 300-Case Simulation (`N=300` seeded workflows)**: `reports/benchmark.json` & `reports/benchmark.md`:
  - `Spearman r = -0.1762` (`N=95,824` delivered orders): `on_time_or_early` (`9.23%` 1–2★ share, mean `4.291`) vs `late_gt_5_days` (`78.14%` 1–2★ share, mean `1.738`)
  - Routing Accuracy vs Spec (`300/300` both flows, `p95=0.0047 ms`): Fixed-Rule `manual_review=119`, `auto_rejected=122`, `auto_approved=59` vs Guided Flow `manual_review=77` (`-35.3%`), `merchant_inspection=107`, `instant_refund_approved=26`, `guided_grace_review=1`, `out_of_window_closed=87`, `escalated_billing_check=2`
- **Product Docs & Honesty**: `docs/PRD.md`, `docs/event_taxonomy.md`, `docs/usability_scenarios.md` (**0 human interviews conducted**).
- **Verification**: `reports/test_results.txt` (`ruff check .` 0 errors, `pytest -v` 2/2 passed in `3.84s`, Playwright E2E `return_rows=1, plotly_svgs=26, console_errors=0, page_errors=0`) & `reports/ui_dashboard.png`.
- **CI Workaround Note**: GitHub Actions template stored at `ci/github-actions-ci.yml`.
