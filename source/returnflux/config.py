"""Typed configuration loader for ReturnFlux v2."""

from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel


class DatasetConfig(BaseModel):
    name: str
    url: str
    license: str


class PolicyConfig(BaseModel):
    standard_return_window_days: int = 30
    low_value_auto_refund_threshold_brl: float = 120.0
    late_delivery_auto_waive_days: int = 5


class ReturnFluxConfig(BaseModel):
    seed: int = 42
    dataset: DatasetConfig
    policy: PolicyConfig


def get_project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def load_config(config_path: str | Path | None = None) -> ReturnFluxConfig:
    root = get_project_root()
    path = Path(config_path or os.getenv("RETURNFLUX_CONFIG_PATH") or (root / "config" / "default.yaml"))
    if not path.is_absolute():
        path = root / path
    with path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    return ReturnFluxConfig.model_validate(raw)
