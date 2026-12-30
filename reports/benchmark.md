# ReturnFlux v2 Benchmark & Olist Friction Report

- **Source Reconciliation**: `99,441` orders (`diff=0`), Items Total=`R$ 15,843,553.24` (`diff=0.0000`), Payments Total=`R$ 16,008,872.12` (`diff=0.0000`)
- **Observational Correlation (Non-Causal)**: `Spearman r = -0.1762` (`p = 0.00e+00`, `N=95,824`) between carrier delay days and 1–5 review score

## Olist Delivery Segment Descriptive Breakdown

| Segment | Orders | Avg Value | Mean Review (1-5) | Low Review Share (1-2★) |
|---|---:|---:|---:|---:|
| `canceled_or_unavailable` | `1,200` | `R$ 87.74` | `1.666` | `80.67%` |
| `late_gt_5_days` | `3,659` | `R$ 182.48` | `1.738` | `78.14%` |
| `missing_delivery_date` | `1,649` | `R$ 184.71` | `1.817` | `75.50%` |
| `late_1_to_5_days` | `2,722` | `R$ 163.91` | `2.989` | `41.15%` |
| `on_time_or_early` | `89,443` | `R$ 158.49` | `4.291` | `9.23%` |

## 300-Case Return Workflow Routing Benchmark (`SIMULATED_RETURN_WORKFLOW`)
- **Fixed-Rule Routing Accuracy vs Spec**: `300/300` (`1.0000`) — breakdown `{'auto_rejected': 122, 'auto_approved': 59, 'manual_review': 119}`
- **Guided Flow Routing Accuracy vs Spec**: `300/300` (`1.0000`) — breakdown `{'guided_grace_review': 1, 'out_of_window_closed': 87, 'instant_refund_approved': 26, 'merchant_inspection': 107, 'manual_review': 77, 'escalated_billing_check': 2}`
- **Triage Task Latency**: `p50=0.0025 ms`, `p95=0.0047 ms`
- **Human Usability Sessions Conducted**: `0` (`docs/usability_scenarios.md` unexecuted blueprint only)
