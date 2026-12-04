#!/usr/bin/env python3
"""Bounded lore loop driver.

One fresh-context agent invocation per iteration, a git checkpoint after each
iteration, threshold evaluation, phase gates, demotion, and a PRINT-ONLY
rollback command. This script never runs ``git reset --hard``.

Usage:
    python scripts/loop.py --max-iterations 3 --phase 1
    python scripts/loop.py --dry-run
    python scripts/loop.py --dry-run --simulate-failure
"""

from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_STATE = REPO_ROOT / "wiki/phase.yaml"
DEFAULT_THRESHOLDS = REPO_ROOT / "loop_thresholds.yaml"
DEFAULT_LOG = REPO_ROOT / "wiki/log.md"
DEFAULT_QUESTIONS = REPO_ROOT / "wiki/questions.md"
DEFAULT_PROMPT_DIR = REPO_ROOT / "wiki/iterations"


def load_yaml(path: str | Path) -> dict:
    candidate = Path(path)
    if not candidate.is_file():
        return {}
    with open(candidate, "r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    return data if isinstance(data, dict) else {}


def save_yaml(path: str | Path, data: dict) -> None:
    candidate = Path(path)
    candidate.parent.mkdir(parents=True, exist_ok=True)
    with open(candidate, "w", encoding="utf-8") as handle:
        yaml.safe_dump(data, handle, sort_keys=False, default_flow_style=False)


def timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def append_log(path: str | Path, event_type: str, title: str, body: list[str]) -> None:
    candidate = Path(path)
    candidate.parent.mkdir(parents=True, exist_ok=True)
    heading = f"## [{timestamp()}] {event_type} | {title}"
    with open(candidate, "a", encoding="utf-8") as handle:
        handle.write("\n" + heading + "\n\n")
        for line in body:
            handle.write(line + "\n")
        handle.write("\n")


def is_stub_command(command: str | None) -> bool:
    """Return True when the agent command is unset or the intentional stub."""
    if not command or not str(command).strip():
        return True
    tokens = shlex.split(str(command))
    if not tokens:
        return True
    return tokens[0].lower() in {"stub", "true", "false"}


def blocking_questions(path: str | Path) -> list[str]:
    """Return unresolved blocking questions from wiki/questions.md."""
    candidate = Path(path)
    if not candidate.is_file():
        return []
    lines = candidate.read_text(encoding="utf-8").splitlines()
    in_blocking = False
    questions: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("## "):
            in_blocking = stripped.lower() == "## blocking"
            continue
        if not in_blocking:
            continue
        if not stripped or stripped.startswith("<!--") or stripped == "_(none)_":
            continue
        if stripped.startswith("- ") or stripped.startswith("### ") or stripped.startswith("Q-"):
            questions.append(stripped)
    return questions


def evaluate_result(result: dict, thresholds: dict) -> list[str]:
    """Return a list of breached thresholds for one iteration result."""
    breaches: list[str] = []
    if result.get("missing_result"):
        breaches.append("missing or invalid iteration result")
    test_failure_rate = float(result.get("test_failure_rate", 0.0) or 0.0)
    new_contradictions = int(result.get("new_contradictions", 0) or 0)
    reverify_failures = int(result.get("promotion_reverify_failures", 0) or 0)

    if test_failure_rate >= float(thresholds.get("test_failure_rate_halt", 0.2)):
        breaches.append(
            f"test_failure_rate {test_failure_rate:.0%} >= "
            f"{float(thresholds.get('test_failure_rate_halt', 0.2)):.0%}"
        )
    if new_contradictions >= int(thresholds.get("new_contradiction_halt", 2)):
        breaches.append(
            f"new_contradictions {new_contradictions} >= "
            f"{int(thresholds.get('new_contradiction_halt', 2))}"
        )
    if reverify_failures >= int(thresholds.get("promotion_reverify_halt", 3)):
        breaches.append(
            f"promotion_reverify_failures {reverify_failures} >= "
            f"{int(thresholds.get('promotion_reverify_halt', 3))}"
        )
    return breaches


def evaluate_gate(phase: int, verified_promotions: int, thresholds: dict) -> int | None:
    """Return the next phase when its gate is satisfied, else None."""
    if phase == 1:
        gate = int(thresholds.get("phase_1_to_2_gate", 3))
        if verified_promotions >= gate:
            return 2
    elif phase == 2:
        gate = int(thresholds.get("phase_2_to_3_gate", 5))
        if verified_promotions >= gate:
            return 3
    return None


def apply_iteration_result(state: dict, result: dict, thresholds: dict) -> dict:
    """Apply one fake/real iteration result to the state.

    Returns a dict with ``action`` (halt | promote | continue), the updated
    ``state``, ``breaches``, and optional ``from_phase`` / ``to_phase``.
    """
    current_phase = int(state.get("phase", 1))
    breaches = evaluate_result(result, thresholds)
    updated = dict(state)

    if breaches:
        new_phase = max(1, current_phase - 1)
        updated["phase"] = new_phase
        updated["consecutive_clean_iterations"] = 0
        updated["last_demotion"] = (
            f"Phase {current_phase} -> {new_phase} ({'; '.join(breaches)})"
        )
        return {
            "action": "halt",
            "state": updated,
            "breaches": breaches,
            "from_phase": current_phase,
            "to_phase": new_phase,
        }

    updated["consecutive_clean_iterations"] = int(
        state.get("consecutive_clean_iterations", 0)
    ) + 1
    updated["verified_promotions"] = int(state.get("verified_promotions", 0)) + int(
        result.get("verified_promotions", 0) or 0
    )
    next_phase = evaluate_gate(
        current_phase, updated["verified_promotions"], thresholds
    )
    if next_phase is not None:
        updated["phase"] = next_phase
        updated["verified_promotions"] = 0
        updated["consecutive_clean_iterations"] = 0
        return {
            "action": "promote",
            "state": updated,
            "breaches": [],
            "from_phase": current_phase,
            "to_phase": next_phase,
        }
    return {
        "action": "continue",
        "state": updated,
        "breaches": [],
        "from_phase": current_phase,
        "to_phase": current_phase,
    }


def run_agent(command: str, prompt_file: Path, iteration: int, phase: int) -> int:
    """Invoke one fresh-context agent process."""
    rendered = command.format(
        prompt_file=str(prompt_file),
        iteration=iteration,
        phase=phase,
        intent="",
    )
    result = subprocess.run(
        shlex.split(rendered),
        cwd=str(REPO_ROOT),
        check=False,
    )
    return result.returncode


def create_checkpoint(iteration: int) -> bool:
    """Commit and tag checkpoint/iter-<n>; returns success."""
    tag = f"checkpoint/iter-{iteration}"
    commands = [
        ["git", "add", "-A"],
        ["git", "commit", "-m", f"iteration: {iteration}", "--allow-empty"],
        ["git", "tag", "-a", tag, "-m", f"Loop iteration {iteration}"],
    ]
    for command in commands:
        result = subprocess.run(
            command, cwd=str(REPO_ROOT), capture_output=True, text=True, check=False
        )
        if result.returncode != 0:
            print(f"checkpoint failed: {' '.join(command)}", file=sys.stderr)
            print(result.stderr.strip(), file=sys.stderr)
            return False
    print(f"checkpoint created: {tag}")
    return True


def read_iteration_result(prompt_dir: Path, iteration: int) -> dict | None:
    """Return the agent's result JSON, or None when missing/invalid."""
    path = prompt_dir / f"iter-{iteration}-result.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Lore loop driver")
    parser.add_argument("--max-iterations", type=int, default=None)
    parser.add_argument("--phase", type=int, choices=(1, 2, 3), default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--simulate-failure",
        action="store_true",
        help="Halt, demote, and log a failure without invoking the agent or git",
    )
    parser.add_argument("--state", default=str(DEFAULT_STATE))
    parser.add_argument("--thresholds", default=str(DEFAULT_THRESHOLDS))
    parser.add_argument("--log", default=str(DEFAULT_LOG))
    parser.add_argument("--questions", default=str(DEFAULT_QUESTIONS))
    parser.add_argument("--prompt-dir", default=str(DEFAULT_PROMPT_DIR))
    args = parser.parse_args(argv)

    thresholds = load_yaml(args.thresholds)
    state = load_yaml(args.state)
    if not state:
        state = {"phase": 1, "iteration": 0, "verified_promotions": 0}

    phase = int(args.phase if args.phase is not None else state.get("phase", 1))
    state["phase"] = phase
    max_iterations = args.max_iterations
    if max_iterations is None:
        max_iterations = int(
            thresholds.get("max_iterations", {}).get(f"phase_{phase}", 10)
        )

    print(f"Loop driver: Phase {phase}, max {max_iterations} iterations")
    print(f"State: {state}")

    if args.simulate_failure:
        result = {
            "test_failure_rate": 1.0,
            "new_contradictions": 0,
            "promotion_reverify_failures": 0,
        }
        outcome = apply_iteration_result(state, result, thresholds)
        updated = outcome["state"]
        updated["iteration"] = int(state.get("iteration", 0)) + 1
        save_yaml(args.state, updated)
        append_log(
            args.log,
            "incident",
            "simulated failure halt",
            [
                f"- Phase before/after: {outcome['from_phase']} -> {outcome['to_phase']}",
                f"- Trigger: simulated_failure ({'; '.join(outcome['breaches'])})",
                "- Failed scope: loop",
                f"- Restored checkpoint: {updated.get('last_checkpoint') or 'none'}",
                "- Preserved state: none",
                "- Affected paths: wiki/phase.yaml, wiki/log.md",
                "- Follow-up: inspect the failing iteration; rerun after fixing.",
            ],
        )
        print(f"HALT: {'; '.join(outcome['breaches'])}")
        print(f"Phase demoted: {outcome['from_phase']} -> {outcome['to_phase']}")
        print("Rollback command (PRINT ONLY, not executed):")
        print(
            "  git reset --hard "
            f"{updated.get('last_checkpoint') or 'checkpoint/bootstrap'}"
        )
        return 1

    command = thresholds.get("agent_command")
    if not args.dry_run and is_stub_command(command):
        print(
            "ERROR: agent_command is unset or still the stub in "
            f"{args.thresholds}. Set the real launcher before running outside "
            "--dry-run.",
            file=sys.stderr,
        )
        return 2

    # Phase 1 help-me questions are blocking.
    if phase == 1:
        questions = blocking_questions(args.questions)
        if questions:
            message = "Phase 1 blocking question(s) unresolved: " + "; ".join(questions)
            print(f"STOP: {message}")
            if not args.dry_run:
                append_log(
                    args.log,
                    "help-me",
                    "Phase 1 blocking stop",
                    [
                        "- Phase: 1",
                        f"- Blocking questions: {'; '.join(questions)}",
                        "- Follow-up: wait for a human answer before iterating.",
                    ],
                )
            return 2

    if args.dry_run:
        print("Dry run: no agent invocation and no git changes.")
        print(f"  Would run up to {max_iterations} iteration(s) in Phase {phase}.")
        print(
            "  Would tag: "
            + ", ".join(f"checkpoint/iter-{n}" for n in range(1, max_iterations + 1))
        )
        return 0

    prompt_dir = Path(args.prompt_dir)
    prompt_dir.mkdir(parents=True, exist_ok=True)

    for _ in range(max_iterations):
        iteration = int(state.get("iteration", 0)) + 1
        state["iteration"] = iteration

        prompt_file = prompt_dir / f"iter-{iteration}-prompt.md"
        prompt_file.write_text(
            "# Loop iteration\n\n"
            f"- Phase: {phase}\n"
            f"- Iteration: {iteration}\n"
            "- Completion condition: finish the active until-done task.\n",
            encoding="utf-8",
        )

        print(f"\n--- Iteration {iteration} ---")
        return_code = run_agent(str(command), prompt_file, iteration, phase)
        result = read_iteration_result(prompt_dir, iteration)
        if return_code != 0 or result is None:
            print(
                f"agent result unavailable (exit={return_code}); failing closed",
                file=sys.stderr,
            )
            result = {"missing_result": True}

        outcome = apply_iteration_result(state, result, thresholds)
        state = outcome["state"]

        if outcome["action"] == "halt":
            save_yaml(args.state, state)
            append_log(
                args.log,
                "incident",
                "threshold halt",
                [
                    f"- Phase before/after: {outcome['from_phase']} -> {outcome['to_phase']}",
                    f"- Trigger: {'; '.join(outcome['breaches'])}",
                    "- Failed scope: iteration",
                    f"- Restored checkpoint: {state.get('last_checkpoint') or 'none'}",
                    "- Preserved state: none",
                    "- Affected paths: wiki/phase.yaml, wiki/log.md",
                    "- Follow-up: inspect the failing iteration; rerun after fixing.",
                ],
            )
            print(f"HALT: {'; '.join(outcome['breaches'])}")
            print(f"Phase demoted: {outcome['from_phase']} -> {outcome['to_phase']}")
            print("Rollback command (PRINT ONLY, not executed):")
            print(
                "  git reset --hard "
                f"{state.get('last_checkpoint') or 'checkpoint/bootstrap'}"
            )
            return 1

        if outcome["action"] == "promote":
            append_log(
                args.log,
                "phase",
                f"Phase {outcome['from_phase']} -> {outcome['to_phase']}",
                [
                    f"- Previous phase: {outcome['from_phase']}",
                    f"- New phase: {outcome['to_phase']}",
                    "- Gate evidence: verified promotion gate satisfied",
                    "- Follow-up: continue in the new phase.",
                ],
            )
            print(f"PHASE PROMOTED: {outcome['from_phase']} -> {outcome['to_phase']}")
            phase = outcome["to_phase"]

        if not create_checkpoint(iteration):
            save_yaml(args.state, state)
            return 1
        state["last_checkpoint"] = f"checkpoint/iter-{iteration}"
        save_yaml(args.state, state)

    print(f"\nLoop complete: Phase {state['phase']}, {max_iterations} iteration(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
