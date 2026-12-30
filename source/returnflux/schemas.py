"""Pydantic schemas for ReturnFlux v2 after-sales return requests, triage & merchant review."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

IssueReason = Literal[
    "damaged_in_transit",
    "wrong_item",
    "late_delivery",
    "unopened_changed_mind",
    "missing_parts",
]
ItemCondition = Literal["unopened", "opened_good", "damaged", "UNKNOWN"]
RestockDisposition = Literal["restock_grade_a", "refurbish_check", "liquidate_or_carrier_claim", "pending"]
FlowMode = Literal["guided", "fixed_rule"]


class ReturnSubmitRequest(BaseModel):
    order_id: str = Field(min_length=4, max_length=64)
    reason: IssueReason = "damaged_in_transit"
    item_condition: ItemCondition = "damaged"
    days_since_delivery: int = Field(default=7, ge=0, le=365)
    flow_mode: FlowMode = "guided"
    note: str = Field(default="", max_length=400)
    idempotency_key: str = Field(min_length=2, max_length=128)


class RestockReviewRequest(BaseModel):
    disposition: RestockDisposition
    reviewer: str = Field(min_length=1, max_length=80)
    approve_simulated_refund: bool = True
    note: str = Field(default="", max_length=400)


class EscalateSupportRequest(BaseModel):
    return_id: str = Field(min_length=3, max_length=40)
    priority: Literal["normal", "high"] = "high"
    description: str = Field(min_length=4, max_length=500)
