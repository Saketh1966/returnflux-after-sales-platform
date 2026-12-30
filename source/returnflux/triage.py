"""Fixed-rule vs guided after-sales return triage and simulated restocking router."""

from __future__ import annotations

from typing import Any


def evaluate_fixed_rule_triage(
    order_status: str,
    order_brl: float,
    days_since_delivery: int,
    delivery_delay_days: int | None,
    reason: str,
    item_condition: str,
    window_days: int = 30,
    auto_refund_cap_brl: float = 120.0,
) -> dict[str, Any]:
    """Legacy rigid policy: blind window cutoffs and heavy manual escalation."""
    if order_status in {"canceled", "unavailable"}:
        return {
            "routing_state": "manual_review",
            "recommended_disposition": "pending",
            "simulated_refund_brl": 0.0,
            "reason_detail": "Order status canceled/unavailable requires manual payment trace.",
        }
    if days_since_delivery > window_days:
        return {
            "routing_state": "auto_rejected",
            "recommended_disposition": "pending",
            "simulated_refund_brl": 0.0,
            "reason_detail": f"Exceeded rigid {window_days}-day window ({days_since_delivery}d); ignores carrier delay.",
        }
    if item_condition == "UNKNOWN" or order_brl > auto_refund_cap_brl or reason == "missing_parts":
        return {
            "routing_state": "manual_review",
            "recommended_disposition": "refurbish_check",
            "simulated_refund_brl": 0.0,
            "reason_detail": "Routed to manual review queue under fixed cap/condition gate.",
        }
    disp = "restock_grade_a" if item_condition == "unopened" else "liquidate_or_carrier_claim"
    return {
        "routing_state": "auto_approved",
        "recommended_disposition": disp,
        "simulated_refund_brl": round(order_brl, 2),
        "reason_detail": "Within fixed window and low-value cap.",
    }


def evaluate_guided_triage(
    order_status: str,
    order_brl: float,
    days_since_delivery: int,
    delivery_delay_days: int | None,
    reason: str,
    item_condition: str,
    window_days: int = 30,
    auto_refund_cap_brl: float = 120.0,
    late_waive_days: int = 5,
) -> dict[str, Any]:
    """Proposed guided context-aware flow preserving UNKNOWN safety and carrier-late grace."""
    if order_status in {"canceled", "unavailable"}:
        return {
            "routing_state": "escalated_billing_check",
            "recommended_disposition": "pending",
            "simulated_refund_brl": round(order_brl, 2),
            "reason_detail": f"Order marked {order_status}; routed cleanly to billing settlement check.",
        }

    # Explicit UNKNOWN item condition MUST hold for verification rather than auto-refunding!
    if item_condition == "UNKNOWN":
        return {
            "routing_state": "manual_review",
            "recommended_disposition": "pending",
            "simulated_refund_brl": 0.0,
            "reason_detail": "Item condition UNKNOWN; guided prompt holds until evidence check.",
        }

    late_days = int(delivery_delay_days) if delivery_delay_days is not None else 0
    carrier_grace = late_days >= late_waive_days and reason in {"damaged_in_transit", "late_delivery", "wrong_item"}

    if days_since_delivery > window_days:
        if carrier_grace and days_since_delivery <= window_days + 15:
            disp = "liquidate_or_carrier_claim" if item_condition == "damaged" else "restock_grade_a"
            return {
                "routing_state": "guided_grace_review",
                "recommended_disposition": disp,
                "simulated_refund_brl": 0.0,
                "reason_detail": f"Carrier delayed {late_days}d (>= {late_waive_days}d grace); extended from rigid cutoff to guided review.",
            }
        return {
            "routing_state": "out_of_window_closed",
            "recommended_disposition": "pending",
            "simulated_refund_brl": 0.0,
            "reason_detail": f"Exceeded maximum {window_days}d (+grace) eligibility window ({days_since_delivery}d).",
        }

    # Active return window
    if item_condition == "unopened" and order_brl <= auto_refund_cap_brl:
        return {
            "routing_state": "instant_refund_approved",
            "recommended_disposition": "restock_grade_a",
            "simulated_refund_brl": round(order_brl, 2),
            "reason_detail": "Unopened within window & below instant cap -> restock_grade_a + simulated refund.",
        }

    if reason in {"damaged_in_transit", "wrong_item"} and late_days >= late_waive_days and order_brl <= auto_refund_cap_brl:
        return {
            "routing_state": "instant_refund_approved",
            "recommended_disposition": "liquidate_or_carrier_claim",
            "simulated_refund_brl": round(order_brl, 2),
            "reason_detail": f"Verified transit damage/late carrier ({late_days}d) under cap -> carrier claim.",
        }

    disp = "restock_grade_a" if item_condition == "unopened" else (
        "liquidate_or_carrier_claim" if item_condition == "damaged" else "refurbish_check"
    )
    return {
        "routing_state": "merchant_inspection",
        "recommended_disposition": disp,
        "simulated_refund_brl": 0.0,
        "reason_detail": f"Eligible in-window return routed to merchant inspection ({disp}).",
    }
