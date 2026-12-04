"""Loop thresholds configuration loader.

The canonical configuration lives at the repository root:
``loop_thresholds.yaml``.
"""

from __future__ import annotations

from pathlib import Path

import yaml

DEFAULT_PATH = Path("loop_thresholds.yaml")


def load_thresholds(path: str | Path | None = None) -> dict:
    """Load loop thresholds from the canonical YAML file."""
    config_path = Path(path) if path is not None else DEFAULT_PATH
    if not config_path.is_file():
        raise FileNotFoundError(f"loop thresholds not found: {config_path}")
    with open(config_path, "r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{config_path} must contain a YAML mapping")
    return data
