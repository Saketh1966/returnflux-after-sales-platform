"""Safe-key DuckDB aggregation, reconciliation & Olist friction analytics."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd


class OlistMart:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def _connect(self) -> duckdb.DuckDBPyConnection:
        return duckdb.connect(str(self.db_path))

    def ingest_raw_csvs(self, raw_dir: Path) -> dict[str, Any]:
        req_files = {
            "orders": raw_dir / "olist_orders_dataset.csv",
            "items": raw_dir / "olist_order_items_dataset.csv",
            "payments": raw_dir / "olist_order_payments_dataset.csv",
            "reviews": raw_dir / "olist_order_reviews_dataset.csv",
            "products": raw_dir / "olist_products_dataset.csv",
            "translations": raw_dir / "product_category_name_translation.csv",
            "customers": raw_dir / "olist_customers_dataset.csv",
        }
        for k, fp in req_files.items():
            if not fp.exists():
                raise FileNotFoundError(f"Missing {k} CSV at {fp}")

        with self._connect() as conn:
            # 1:1 pre-aggregated order-level grain prevents cartesian blowup on multi-item/multi-payment orders!
            conn.execute(
                f"""
                CREATE OR REPLACE TABLE raw_items AS SELECT * FROM read_csv_auto('{req_files["items"].as_posix()}');
                CREATE OR REPLACE TABLE raw_payments AS SELECT * FROM read_csv_auto('{req_files["payments"].as_posix()}');
                CREATE OR REPLACE TABLE raw_reviews AS SELECT * FROM read_csv_auto('{req_files["reviews"].as_posix()}');
                CREATE OR REPLACE TABLE raw_orders AS SELECT * FROM read_csv_auto('{req_files["orders"].as_posix()}');
                CREATE OR REPLACE TABLE raw_products AS SELECT * FROM read_csv_auto('{req_files["products"].as_posix()}');
                CREATE OR REPLACE TABLE raw_trans AS SELECT * FROM read_csv_auto('{req_files["translations"].as_posix()}');
                CREATE OR REPLACE TABLE raw_customers AS SELECT * FROM read_csv_auto('{req_files["customers"].as_posix()}');

                CREATE OR REPLACE TABLE order_items_agg AS
                SELECT
                    i.order_id,
                    COUNT(*) AS item_count,
                    SUM(i.price) AS items_price_brl,
                    SUM(i.freight_value) AS freight_brl,
                    SUM(i.price + i.freight_value) AS order_items_total_brl,
                    MIN(COALESCE(t.product_category_name_english, p.product_category_name, 'UNKNOWN')) AS primary_category
                FROM raw_items i
                LEFT JOIN raw_products p ON i.product_id = p.product_id
                LEFT JOIN raw_trans t ON p.product_category_name = t.product_category_name
                GROUP BY i.order_id;

                CREATE OR REPLACE TABLE order_payments_agg AS
                SELECT
                    order_id,
                    COUNT(*) AS payment_installment_rows,
                    SUM(payment_value) AS payment_total_brl
                FROM raw_payments
                GROUP BY order_id;

                CREATE OR REPLACE TABLE order_reviews_agg AS
                SELECT
                    order_id,
                    COUNT(*) AS review_count,
                    AVG(review_score) AS review_score,
                    MIN(review_score) AS min_review_score
                FROM raw_reviews
                GROUP BY order_id;

                CREATE OR REPLACE TABLE order_facts AS
                SELECT
                    o.order_id,
                    o.customer_id,
                    c.customer_state,
                    o.order_status,
                    o.order_purchase_timestamp,
                    o.order_delivered_customer_date,
                    o.order_estimated_delivery_date,
                    CASE
                        WHEN o.order_delivered_customer_date IS NOT NULL
                             AND o.order_estimated_delivery_date IS NOT NULL
                        THEN DATE_DIFF('day', CAST(o.order_estimated_delivery_date AS TIMESTAMP), CAST(o.order_delivered_customer_date AS TIMESTAMP))
                        ELSE NULL
                    END AS delivery_delay_days,
                    COALESCE(ia.item_count, 0) AS item_count,
                    COALESCE(ia.items_price_brl, 0.0) AS items_price_brl,
                    COALESCE(ia.freight_brl, 0.0) AS freight_brl,
                    COALESCE(ia.order_items_total_brl, 0.0) AS order_items_total_brl,
                    COALESCE(ia.primary_category, 'UNKNOWN') AS primary_category,
                    COALESCE(pa.payment_total_brl, 0.0) AS payment_total_brl,
                    ra.review_score,
                    ra.min_review_score
                FROM raw_orders o
                LEFT JOIN raw_customers c ON o.customer_id = c.customer_id
                LEFT JOIN order_items_agg ia ON o.order_id = ia.order_id
                LEFT JOIN order_payments_agg pa ON o.order_id = pa.order_id
                LEFT JOIN order_reviews_agg ra ON o.order_id = ra.order_id;
                """
            )

            rec = conn.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM raw_orders) AS raw_orders_count,
                    (SELECT COUNT(*) FROM order_facts) AS mart_orders_count,
                    (SELECT SUM(price + freight_value) FROM raw_items) AS raw_items_sum_brl,
                    (SELECT SUM(order_items_total_brl) FROM order_facts) AS mart_items_sum_brl,
                    (SELECT SUM(payment_value) FROM raw_payments) AS raw_payments_sum_brl,
                    (SELECT SUM(payment_total_brl) FROM order_facts) AS mart_payments_sum_brl,
                    (SELECT COUNT(*) FROM order_facts WHERE review_score IS NULL) AS missing_reviews_count,
                    (SELECT COUNT(*) FROM order_facts WHERE order_status = 'delivered' AND delivery_delay_days > 0) AS late_delivered_count,
                    (SELECT COUNT(*) FROM order_facts WHERE order_status = 'delivered') AS delivered_count
                """
            ).fetchone()

        zip_p = raw_dir / "olist_brazilian_ecommerce.zip"
        zip_sha = hashlib.sha256(zip_p.read_bytes()).hexdigest() if zip_p.exists() else "UNKNOWN"
        raw_orders_cnt, mart_orders_cnt, raw_it, mart_it, raw_pay, mart_pay, miss_rev, late_cnt, deliv_cnt = rec
        return {
            "zip_sha256": zip_sha,
            "raw_orders_count": int(raw_orders_cnt),
            "mart_orders_count": int(mart_orders_cnt),
            "order_row_diff": int(mart_orders_cnt - raw_orders_cnt),
            "raw_items_sum_brl": round(float(raw_it), 2),
            "mart_items_sum_brl": round(float(mart_it), 2),
            "items_reconciliation_diff_brl": round(float(mart_it - raw_it), 4),
            "raw_payments_sum_brl": round(float(raw_pay), 2),
            "mart_payments_sum_brl": round(float(mart_pay), 2),
            "payments_reconciliation_diff_brl": round(float(mart_pay - raw_pay), 4),
            "missing_reviews_count": int(miss_rev),
            "delivered_orders_count": int(deliv_cnt),
            "late_delivered_orders_count": int(late_cnt),
            "late_delivery_rate": round(float(late_cnt) / max(int(deliv_cnt), 1), 4),
        }

    def get_friction_segments(self) -> list[dict[str, Any]]:
        """Descriptive correlation segments (never causal) relating delivery delay buckets to review scores."""
        with self._connect() as conn:
            df = conn.execute(
                """
                SELECT
                    CASE
                        WHEN order_status IN ('canceled', 'unavailable') THEN 'canceled_or_unavailable'
                        WHEN delivery_delay_days IS NULL THEN 'missing_delivery_date'
                        WHEN delivery_delay_days <= 0 THEN 'on_time_or_early'
                        WHEN delivery_delay_days BETWEEN 1 AND 5 THEN 'late_1_to_5_days'
                        ELSE 'late_gt_5_days'
                    END AS delivery_segment,
                    COUNT(*) AS order_count,
                    ROUND(AVG(order_items_total_brl), 2) AS avg_order_brl,
                    ROUND(AVG(review_score), 3) AS avg_review_score,
                    ROUND(AVG(CASE WHEN review_score <= 2 THEN 1.0 ELSE 0.0 END), 4) AS low_review_share
                FROM order_facts
                WHERE review_score IS NOT NULL
                GROUP BY delivery_segment
                ORDER BY low_review_share DESC
                """
            ).fetchdf()
        return _clean_df(df)

    def get_top_friction_categories(self, limit: int = 12) -> list[dict[str, Any]]:
        with self._connect() as conn:
            df = conn.execute(
                """
                SELECT
                    primary_category,
                    COUNT(*) AS order_count,
                    ROUND(AVG(order_items_total_brl), 2) AS avg_order_brl,
                    ROUND(AVG(CASE WHEN delivery_delay_days > 0 THEN 1.0 ELSE 0.0 END), 4) AS late_rate,
                    ROUND(AVG(CASE WHEN review_score <= 2 THEN 1.0 ELSE 0.0 END), 4) AS low_review_rate
                FROM order_facts
                WHERE review_score IS NOT NULL AND primary_category != 'UNKNOWN'
                GROUP BY primary_category
                HAVING COUNT(*) >= 300
                ORDER BY low_review_rate DESC
                LIMIT ?
                """,
                [limit],
            ).fetchdf()
        return _clean_df(df)

    def lookup_order(self, order_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            df = conn.execute("SELECT * FROM order_facts WHERE order_id = ?", [order_id]).fetchdf()
        if df.empty:
            return None
        return _clean_df(df)[0]

    def sample_orders(self, limit: int = 300, seed: int = 42) -> list[dict[str, Any]]:
        with self._connect() as conn:
            df = conn.execute(
                f"""
                SELECT * FROM order_facts
                WHERE order_items_total_brl > 0
                USING SAMPLE {limit} ROWS (reservoir, {seed})
                """
            ).fetchdf()
        return _clean_df(df)


def _clean_df(df: pd.DataFrame) -> list[dict[str, Any]]:
    recs = df.to_dict(orient="records")
    out = []
    for r in recs:
        clean_r: dict[str, Any] = {}
        for k, v in r.items():
            if isinstance(v, (float, np.floating)) and (np.isnan(v) or np.isinf(v)):
                clean_r[k] = None
            elif hasattr(v, "isoformat"):
                clean_r[k] = v.isoformat()
            else:
                clean_r[k] = v
        out.append(clean_r)
    return out
