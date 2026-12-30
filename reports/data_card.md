# ReturnFlux v2 Data Card — Olist Brazilian E-Commerce Dataset

## Source, License & Boundary Disclaimer
- **Dataset**: Olist Brazilian E-Commerce Public Dataset (Kaggle)
- **URL**: https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce
- **License**: `CC BY-NC-SA 4.0`
- **ZIP SHA-256**: `967e41e04fc306fe604e2a693f488995a8b41e5047418f8a5c8e4abd6deca784`
- **Safe-Join Reconciliation**: Pre-aggregated `order_items` & `order_payments` to `1:1` `order_id` before joining `orders` and `order_reviews`.
  - Orders Row Diff vs Raw: `0` (`99,441` orders)
  - Order Items Total BRL Diff: `0.0000 R$` (`R$ 15,843,553.24`)
  - Order Payments Total BRL Diff: `0.0000 R$` (`R$ 16,008,872.12`)
- **Delivered Orders Late Rate**: `6.77%` (`6,534` / `96,478`)
- **IMPORTANT GROUND TRUTH LIMIT**: Olist does **not** contain true return requests, damage evidence, or fraud dispositions; all return/refund workflows operate as explicitly labeled seeded simulations (`SIMULATED_RETURN_WORKFLOW`).
