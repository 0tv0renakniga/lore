"""Tests for scripts/loop.py: gates, promotion, demotion, blocking stop, safety."""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.loop import (  # noqa: E402
    apply_iteration_result,
    blocking_questions,
    evaluate_gate,
    evaluate_result,
    main,
)

THRESHOLDS = {
    "max_iterations": {"phase_1": 10, "phase_2": 15, "phase_3": 20},
    "phase_1_to_2_gate": 3,
    "phase_2_to_3_gate": 5,
    "test_failure_rate_halt": 0.2,
    "new_contradiction_halt": 2,
    "promotion_reverify_halt": 3,
    "agent_command": "stub",
}


def write_yaml(path: Path, data):
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def make_env(tmp_path, phase=1, agent_command="stub", blocking=False):
    state_path = tmp_path / "phase.yaml"
    thresholds_path = tmp_path / "loop_thresholds.yaml"
    log_path = tmp_path / "log.md"
    questions_path = tmp_path / "questions.md"

    write_yaml(
        state_path,
        {
            "phase": phase,
            "iteration": 0,
            "consecutive_clean_iterations": 0,
            "verified_promotions": 0,
            "last_checkpoint": "checkpoint/bootstrap",
            "last_demotion": None,
        },
    )
    thresholds = dict(THRESHOLDS)
    thresholds["agent_command"] = agent_command
    write_yaml(thresholds_path, thresholds)
    log_path.write_text("# Log\n\n## Events\n", encoding="utf-8")
    if blocking:
        questions_path.write_text(
            "# Questions\n\n## Blocking\n\n- [ ] Q-20261204-test | unresolved\n",
            encoding="utf-8",
        )
    else:
        questions_path.write_text(
            "# Questions\n\n## Blocking\n\n_(none)_\n", encoding="utf-8"
        )
    return state_path, thresholds_path, log_path, questions_path


def test_gate_evaluation():
    assert evaluate_gate(1, 2, THRESHOLDS) is None
    assert evaluate_gate(1, 3, THRESHOLDS) == 2
    assert evaluate_gate(2, 4, THRESHOLDS) is None
    assert evaluate_gate(2, 5, THRESHOLDS) == 3
    assert evaluate_gate(3, 99, THRESHOLDS) is None


def test_promotion_between_phases_with_fake_results():
    state = {"phase": 1, "verified_promotions": 3, "consecutive_clean_iterations": 0}
    outcome = apply_iteration_result(state, {"test_failure_rate": 0.0}, THRESHOLDS)
    assert outcome["action"] == "promote"
    assert outcome["from_phase"] == 1
    assert outcome["to_phase"] == 2

    state = {"phase": 2, "verified_promotions": 5, "consecutive_clean_iterations": 0}
    outcome = apply_iteration_result(state, {"test_failure_rate": 0.0}, THRESHOLDS)
    assert outcome["action"] == "promote"
    assert outcome["to_phase"] == 3


def test_iteration_result_can_advance_the_promotion_counter():
    state = {"phase": 1, "verified_promotions": 2, "consecutive_clean_iterations": 0}
    outcome = apply_iteration_result(
        state, {"test_failure_rate": 0.0, "verified_promotions": 1}, THRESHOLDS
    )
    assert outcome["action"] == "promote"
    assert outcome["to_phase"] == 2


def test_demotion_phase_3_to_2_with_fake_failure():
    state = {"phase": 3, "verified_promotions": 0, "consecutive_clean_iterations": 4}
    outcome = apply_iteration_result(
        state, {"test_failure_rate": 1.0, "new_contradictions": 0}, THRESHOLDS
    )
    assert outcome["action"] == "halt"
    assert outcome["from_phase"] == 3
    assert outcome["to_phase"] == 2
    assert outcome["state"]["phase"] == 2
    assert outcome["state"]["consecutive_clean_iterations"] == 0


def test_missing_iteration_result_fails_closed():
    breaches = evaluate_result({"missing_result": True}, THRESHOLDS)
    assert any("missing or invalid iteration result" in breach for breach in breaches)
    outcome = apply_iteration_result(
        {"phase": 3, "verified_promotions": 0}, {"missing_result": True}, THRESHOLDS
    )
    assert outcome["action"] == "halt"
    assert outcome["to_phase"] == 2


def test_blocking_questions_parser_ignores_none():
    assert blocking_questions(Path("/nonexistent/questions.md")) == []


def test_phase_1_blocking_question_stops_without_mutation(tmp_path):
    state_path, thresholds_path, log_path, questions_path = make_env(
        tmp_path, phase=1, blocking=True
    )
    state_before = state_path.read_bytes()
    log_before = log_path.read_bytes()

    code = main(
        [
            "--dry-run",
            "--state",
            str(state_path),
            "--thresholds",
            str(thresholds_path),
            "--log",
            str(log_path),
            "--questions",
            str(questions_path),
        ]
    )
    assert code == 2
    assert state_path.read_bytes() == state_before
    assert log_path.read_bytes() == log_before


def test_dry_run_makes_no_writes(tmp_path):
    state_path, thresholds_path, log_path, questions_path = make_env(tmp_path, phase=2)
    state_before = state_path.read_bytes()
    log_before = log_path.read_bytes()

    code = main(
        [
            "--dry-run",
            "--state",
            str(state_path),
            "--thresholds",
            str(thresholds_path),
            "--log",
            str(log_path),
            "--questions",
            str(questions_path),
        ]
    )
    assert code == 0
    assert state_path.read_bytes() == state_before
    assert log_path.read_bytes() == log_before


def test_refuses_stub_agent_command_outside_dry_run(tmp_path, capsys):
    state_path, thresholds_path, log_path, questions_path = make_env(
        tmp_path, phase=2, agent_command="stub"
    )
    code = main(
        [
            "--max-iterations",
            "1",
            "--state",
            str(state_path),
            "--thresholds",
            str(thresholds_path),
            "--log",
            str(log_path),
            "--questions",
            str(questions_path),
        ]
    )
    assert code == 2
    assert "agent_command is unset or still the stub" in capsys.readouterr().err


def test_simulate_failure_demotes_and_logs(tmp_path):
    state_path, thresholds_path, log_path, questions_path = make_env(tmp_path, phase=3)

    code = main(
        [
            "--dry-run",
            "--simulate-failure",
            "--state",
            str(state_path),
            "--thresholds",
            str(thresholds_path),
            "--log",
            str(log_path),
            "--questions",
            str(questions_path),
        ]
    )
    assert code == 1
    state = yaml.safe_load(state_path.read_text(encoding="utf-8"))
    assert state["phase"] == 2
    assert "Phase 3 -> 2" in state["last_demotion"]
    log = log_path.read_text(encoding="utf-8")
    assert "simulated failure halt" in log
    assert "Phase before/after: 3 -> 2" in log


def test_dry_run_reports_iteration_tags(tmp_path, capsys):
    state_path, thresholds_path, log_path, questions_path = make_env(tmp_path, phase=2)
    code = main(
        [
            "--dry-run",
            "--max-iterations",
            "4",
            "--state",
            str(state_path),
            "--thresholds",
            str(thresholds_path),
            "--log",
            str(log_path),
            "--questions",
            str(questions_path),
        ]
    )
    assert code == 0
    output = capsys.readouterr().out
    assert "checkpoint/iter-4" in output
