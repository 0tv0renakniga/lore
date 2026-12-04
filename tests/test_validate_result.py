"""Tests for scripts/validate_result.py: result schema and CLI behavior."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.validate_result import load_result, main, validate_result  # noqa: E402


def valid_result(**overrides):
    result = {
        "test_failure_rate": 0.0,
        "new_contradictions": 0,
        "promotion_reverify_failures": 0,
        "verified_promotions": 0,
        "summary": "did the task",
        "status": "done",
    }
    result.update(overrides)
    return result


def test_valid_result_has_no_errors():
    assert validate_result(valid_result()) == []


def test_missing_key_is_reported():
    result = valid_result()
    del result["summary"]
    assert any("summary" in error for error in validate_result(result))


def test_failure_rate_range_is_enforced():
    assert validate_result(valid_result(test_failure_rate=1.5))
    assert validate_result(valid_result(test_failure_rate=-0.1))
    assert validate_result(valid_result(test_failure_rate="0.0"))


def test_count_keys_must_be_non_negative_integers():
    assert validate_result(valid_result(new_contradictions=-1))
    assert validate_result(valid_result(verified_promotions=True))
    assert validate_result(valid_result(promotion_reverify_failures=1.5))


def test_status_must_be_done_or_blocked():
    assert validate_result(valid_result(status="maybe"))


def test_load_result_reads_tmp_file(tmp_path):
    path = tmp_path / "iter-1-result.json"
    path.write_text(json.dumps(valid_result()), encoding="utf-8")
    data, errors = load_result(path)
    assert errors == []
    assert data["status"] == "done"


def test_load_result_reports_missing_file(tmp_path):
    data, errors = load_result(tmp_path / "missing.json")
    assert data is None
    assert any("does not exist" in error for error in errors)


def test_main_exit_codes(tmp_path, capsys):
    good = tmp_path / "good.json"
    good.write_text(json.dumps(valid_result()), encoding="utf-8")
    assert main([str(good)]) == 0
    assert "PASSED" in capsys.readouterr().out

    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(valid_result(status="nope")), encoding="utf-8")
    assert main([str(bad)]) == 1
    assert "FAILED" in capsys.readouterr().out
