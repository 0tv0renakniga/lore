#!/usr/bin/env python3
"""Validate the per-iteration result JSON written by the agent.

Required keys and types:
  test_failure_rate           number in [0.0, 1.0]
  new_contradictions          integer >= 0
  promotion_reverify_failures integer >= 0
  verified_promotions         integer >= 0
  summary                     non-empty string
  status                      "done" or "blocked"

Usage:
    python scripts/validate_result.py wiki/iterations/iter-1-result.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

COUNT_KEYS = (
    "new_contradictions",
    "promotion_reverify_failures",
    "verified_promotions",
)
VALID_STATUSES = {"done", "blocked"}


def validate_result(data: object) -> list[str]:
    """Return a list of validation errors (empty means valid)."""
    if not isinstance(data, dict):
        return ["result must be a JSON object"]

    errors: list[str] = []
    if "test_failure_rate" not in data:
        errors.append("missing required key: test_failure_rate")
    else:
        value = data["test_failure_rate"]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            errors.append("test_failure_rate must be a number")
        elif not 0.0 <= float(value) <= 1.0:
            errors.append("test_failure_rate must be between 0.0 and 1.0")

    for key in COUNT_KEYS:
        if key not in data:
            errors.append(f"missing required key: {key}")
        else:
            value = data[key]
            if isinstance(value, bool) or not isinstance(value, int):
                errors.append(f"{key} must be an integer")
            elif value < 0:
                errors.append(f"{key} must be >= 0")

    if "summary" not in data:
        errors.append("missing required key: summary")
    elif not isinstance(data["summary"], str) or not data["summary"].strip():
        errors.append("summary must be a non-empty string")

    if "status" not in data:
        errors.append("missing required key: status")
    elif data["status"] not in VALID_STATUSES:
        errors.append('status must be "done" or "blocked"')

    return errors


def load_result(path: str | Path) -> tuple[dict | None, list[str]]:
    """Load and validate a result file. Returns (data, errors)."""
    candidate = Path(path)
    if not candidate.is_file():
        return None, [f"result file does not exist: {candidate}"]
    try:
        data = json.loads(candidate.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        return None, [f"invalid JSON: {error}"]
    errors = validate_result(data)
    return (data if isinstance(data, dict) else None), errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate an iteration result JSON")
    parser.add_argument("path", help="Path to iter-<n>-result.json")
    args = parser.parse_args(argv)

    data, errors = load_result(args.path)
    if errors:
        print(f"Result FAILED: {len(errors)} error(s)")
        for error in errors:
            print(f"  - {error}")
        return 1
    print(f"Result PASSED: {args.path} ({data['status']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
