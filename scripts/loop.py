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
import os
import re
import shlex
import signal
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from scripts.validate_result import validate_result  # noqa: E402
from scripts.verify_iteration import verify_iteration as run_verification  # noqa: E402

DEFAULT_STATE = REPO_ROOT / "wiki/phase.yaml"
DEFAULT_THRESHOLDS = REPO_ROOT / "loop_thresholds.yaml"
DEFAULT_LOG = REPO_ROOT / "wiki/log.md"
DEFAULT_QUESTIONS = REPO_ROOT / "wiki/questions.md"
DEFAULT_PROMPT_DIR = REPO_ROOT / "wiki/iterations"
DEFAULT_TASKS = REPO_ROOT / "tasks/queue.yaml"
DEFAULT_PROMPT_TEMPLATE = REPO_ROOT / "prompts/iteration.md"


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


def is_stub_command(command: str | list[str] | None) -> bool:
    """Return True when the agent command is unset or the intentional stub."""
    if not command or (isinstance(command, str) and not command.strip()):
        return True
    tokens = normalize_agent_command(command)
    if not tokens:
        return True
    return tokens[0].lower() in {"stub", "true", "false"}


def normalize_agent_command(command: str | list[str] | tuple[str, ...]) -> list[str]:
    """Return a list-form command; strings are split without a shell."""
    if isinstance(command, (list, tuple)):
        return [str(part) for part in command]
    return shlex.split(str(command))


# Write allowlists. Read-only tasks may only change wiki/, graph/, and the
# queue itself; writable tasks also get tasks/, prompts/, and their scope.
READ_ONLY_WRITE_PREFIXES = ("wiki/", "graph/")
WRITABLE_WRITE_PREFIXES = ("wiki/", "graph/", "tasks/", "prompts/")
READ_ONLY_QUEUE_PATH = "tasks/queue.yaml"


def normalize_path(path: str) -> str:
    """Normalize a repo-relative path for prefix comparisons."""
    candidate = str(path).strip().strip('"')
    while candidate.startswith("./"):
        candidate = candidate[2:]
    return candidate


def path_matches(path: str, prefix: str) -> bool:
    """Return True when ``path`` equals ``prefix`` or is under it."""
    candidate = normalize_path(path)
    anchor = normalize_path(prefix).rstrip("/")
    return candidate == anchor or candidate.startswith(anchor + "/")


def git_changed_files(cwd: str | Path = REPO_ROOT) -> list[str]:
    """Return changed paths, including both sides of a rename."""
    result = subprocess.run(
        ["git", "status", "--porcelain", "-uall"],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return []
    paths: list[str] = []
    for line in result.stdout.splitlines():
        if len(line) < 4:
            continue
        path = line[3:]
        if " -> " in path:
            source, target = path.split(" -> ", 1)
            paths.extend(
                part.strip().strip('"') for part in (source, target) if part.strip()
            )
            continue
        path = path.strip().strip('"')
        if path:
            paths.append(path)
    return paths


def task_write_context(task: dict, thresholds: dict) -> dict:
    """Return the write policy derived from one task and the thresholds."""
    return {
        "read_only": bool(task.get("read_only", False)),
        "protected": [str(p) for p in thresholds.get("protected_paths", [])],
        "allow_write": [str(p) for p in (task.get("allow_write") or [])],
        "scope": str(task.get("scope", "")).strip(),
    }


def path_write_allowed(path: str, task: dict, thresholds: dict) -> bool:
    """Single source of truth for whether an iteration may write ``path``.

    Order: an explicit ``allow_write`` override wins, then ``protected_paths``
    always block, then the task's read-only/writable allowlist applies.
    """
    context = task_write_context(task, thresholds)
    candidate = normalize_path(path)
    if any(path_matches(candidate, p) for p in context["allow_write"]):
        return True
    if any(path_matches(candidate, p) for p in context["protected"]):
        return False
    if context["read_only"]:
        if candidate == READ_ONLY_QUEUE_PATH:
            return True
        return any(path_matches(candidate, p) for p in READ_ONLY_WRITE_PREFIXES)
    prefixes = list(WRITABLE_WRITE_PREFIXES)
    if context["scope"]:
        prefixes.append(context["scope"])
    return any(path_matches(candidate, p) for p in prefixes)


def forbidden_dirty_files(
    task: dict, thresholds: dict, cwd: str | Path = REPO_ROOT
) -> list[str]:
    """Return changed paths outside the task's write allowlist."""
    return [
        path
        for path in git_changed_files(cwd)
        if not path_write_allowed(path, task, thresholds)
    ]


def current_head(cwd: str | Path = REPO_ROOT) -> str:
    """Return the current commit SHA, or an empty string on failure."""
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout.strip() if result.returncode == 0 else ""


def changed_paths_since(sha: str, cwd: str | Path = REPO_ROOT) -> list[str]:
    """Return paths changed since ``sha``, including both rename sides."""
    if not sha:
        return git_changed_files(cwd)
    paths: set[str] = set()
    diff = subprocess.run(
        ["git", "diff", "--name-only", "--no-renames", sha],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )
    if diff.returncode == 0:
        paths.update(line for line in diff.stdout.splitlines() if line)
    others = subprocess.run(
        ["git", "ls-files", "--others", "--exclude-standard"],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )
    if others.returncode == 0:
        paths.update(line for line in others.stdout.splitlines() if line)
    return sorted(paths)


def forbidden_paths_since(
    sha: str,
    task: dict,
    thresholds: dict,
    cwd: str | Path = REPO_ROOT,
) -> list[str]:
    """Return paths changed since ``sha`` that the task may not write."""
    return [
        path
        for path in changed_paths_since(sha, cwd)
        if not path_write_allowed(path, task, thresholds)
    ]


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


def load_tasks(path: str | Path = DEFAULT_TASKS) -> list[dict]:
    """Load the task queue, returning only well-formed task mappings."""
    data = load_yaml(path)
    tasks = data.get("tasks", []) if isinstance(data, dict) else []
    return [task for task in tasks if isinstance(task, dict)]


def select_task(tasks: list[dict]) -> dict | None:
    """Return the first pending task, or None when the queue is exhausted."""
    for task in tasks:
        if task.get("status") == "pending":
            return task
    return None


def render_prompt(template: str, task: dict, iteration: int, phase: int) -> str:
    """Substitute known placeholders without interpreting other braces."""
    values = {
        "task_id": task.get("id", ""),
        "task_title": task.get("title", ""),
        "intent": " ".join(str(key) for key in task.get("intent_keywords", [])),
        "scope": task.get("scope", ""),
        "acceptance": task.get("acceptance", ""),
        "iteration": iteration,
        "phase": phase,
    }
    rendered = template
    for key, value in values.items():
        rendered = rendered.replace("{" + key + "}", str(value))
    return rendered


def update_task_status(
    path: str | Path, task_id: str, status: str
) -> bool:
    """Update one task's status in place, preserving comments and layout."""
    if status not in {"pending", "done", "blocked"}:
        raise ValueError(f"invalid task status: {status!r}")
    candidate = Path(path)
    if not candidate.is_file():
        return False
    lines = candidate.read_text(encoding="utf-8").splitlines()
    in_task = False
    for index, line in enumerate(lines):
        if re.match(r"^\s*-\s*id:\s*" + re.escape(task_id) + r"\s*$", line):
            in_task = True
            continue
        if in_task and re.match(r"^\s*-\s*id:\s*", line):
            break
        if in_task:
            match = re.match(r"^(\s*status:\s*)\w+", line)
            if match:
                lines[index] = match.group(1) + status
                candidate.write_text("\n".join(lines) + "\n", encoding="utf-8")
                return True
    return False


def task_status_from_result(result: dict) -> str | None:
    """Map a validated result to a queue status, or None when unchanged."""
    status = result.get("status")
    if status in {"done", "blocked"}:
        return status
    return None


def evaluate_result(result: dict, thresholds: dict) -> list[str]:
    """Return a list of breached thresholds for one iteration result."""
    breaches: list[str] = []
    if result.get("missing_result"):
        breaches.append("missing or invalid iteration result")
    forbidden = result.get("forbidden_paths") or []
    if forbidden:
        breaches.append("forbidden paths modified: " + ", ".join(forbidden))
    if result.get("verification_failed"):
        failed = result.get("verification_failed_checks") or []
        breaches.append(
            "independent verification failed"
            + (f": {', '.join(failed)}" if failed else "")
        )
    if result.get("verification_mismatch"):
        breaches.append("agent result mismatched computed verification")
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


def run_agent(
    command: str | list[str],
    prompt_file: Path,
    iteration: int,
    phase: int,
    intent: str = "",
    cwd: str | Path = REPO_ROOT,
    timeout: float | None = None,
) -> int:
    """Invoke one fresh-context agent process without a shell."""
    tokens = [
        str(part).format(
            prompt_file=str(prompt_file),
            iteration=iteration,
            phase=phase,
            intent=intent,
        )
        for part in normalize_agent_command(command)
    ]
    if not tokens:
        print("agent command is empty", file=sys.stderr)
        return 127
    try:
        process = subprocess.Popen(
            tokens,
            cwd=str(cwd),
            shell=False,
            start_new_session=True,
        )
    except FileNotFoundError as error:
        print(f"agent command not found: {error}", file=sys.stderr)
        return 127

    try:
        return_code = process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()
        print(
            f"agent timed out after {timeout} second(s); process group killed; "
            "failing closed",
            file=sys.stderr,
        )
        return 124
    return return_code


def create_checkpoint(iteration: int, cwd: str | Path = REPO_ROOT) -> bool:
    """Commit and tag checkpoint/iter-<n>; returns success."""
    tag = f"checkpoint/iter-{iteration}"
    commands = [
        ["git", "add", "-A"],
        ["git", "commit", "-m", f"iteration: {iteration}", "--allow-empty"],
        ["git", "tag", "-a", tag, "-m", f"Loop iteration {iteration}"],
    ]
    for command in commands:
        result = subprocess.run(
            command, cwd=str(cwd), capture_output=True, text=True, check=False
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
    parser.add_argument("--tasks", default=str(DEFAULT_TASKS))
    parser.add_argument("--prompt-template", default=str(DEFAULT_PROMPT_TEMPLATE))
    parser.add_argument(
        "--repo-root",
        default=str(REPO_ROOT),
        help="Repository whose git state the loop guards (default: this repo)",
    )
    args = parser.parse_args(argv)
    repo_root = Path(args.repo_root)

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
        tasks = load_tasks(args.tasks)
        task = select_task(tasks)
        if task is None:
            print("  Task queue: no pending task; nothing would run.")
            return 0
        template_path = Path(args.prompt_template)
        if not template_path.is_file():
            print(f"  ERROR: prompt template missing: {template_path}", file=sys.stderr)
            return 2
        iteration = int(state.get("iteration", 0)) + 1
        prompt = render_prompt(
            template_path.read_text(encoding="utf-8"), task, iteration, phase
        )
        print(f"  Selected task: {task.get('id', '?')}")
        print("  Rendered prompt:")
        print("-" * 72)
        print(prompt.rstrip("\n"))
        print("-" * 72)
        return 0

    prompt_dir = Path(args.prompt_dir)
    prompt_dir.mkdir(parents=True, exist_ok=True)
    template_path = Path(args.prompt_template)
    template = template_path.read_text(encoding="utf-8")

    first_task = select_task(load_tasks(args.tasks)) or {}
    dirty = forbidden_dirty_files(first_task, thresholds, repo_root)
    if dirty:
        print(
            "REFUSING TO START: uncommitted changes outside the task's write "
            "allowlist (protected paths and read-only task rules apply):",
            file=sys.stderr,
        )
        for path in dirty:
            print(f"  - {path}", file=sys.stderr)
        print(
            "Commit or revert these files before running the loop.",
            file=sys.stderr,
        )
        return 3

    timeout = thresholds.get("iteration_timeout_seconds")
    timeout = float(timeout) if timeout is not None else None

    for _ in range(max_iterations):
        tasks = load_tasks(args.tasks)
        task = select_task(tasks)
        if task is None:
            print("\nTask queue exhausted: no pending task. Stopping.")
            append_log(
                args.log,
                "loop",
                "task queue exhausted",
                [
                    f"- Phase: {phase}",
                    f"- Iteration reached: {state.get('iteration', 0)}",
                    "- Follow-up: add the next task to tasks/queue.yaml.",
                ],
            )
            break

        iteration = int(state.get("iteration", 0)) + 1
        state["iteration"] = iteration
        task_id = str(task.get("id", ""))

        prompt_file = prompt_dir / f"iter-{iteration}-prompt.md"
        prompt_file.write_text(
            render_prompt(template, task, iteration, phase), encoding="utf-8"
        )

        print(f"\n--- Iteration {iteration} (task {task_id}) ---")
        pre_sha = current_head(repo_root)
        return_code = run_agent(
            command,
            prompt_file,
            iteration,
            phase,
            intent=" ".join(str(key) for key in task.get("intent_keywords", [])),
            cwd=repo_root,
            timeout=timeout,
        )
        result = read_iteration_result(prompt_dir, iteration)
        if return_code != 0 or result is None:
            print(
                f"agent result unavailable (exit={return_code}); failing closed",
                file=sys.stderr,
            )
            result = {"missing_result": True}
        else:
            errors = validate_result(result)
            if errors:
                print(
                    "agent result invalid: " + "; ".join(errors) + "; failing closed",
                    file=sys.stderr,
                )
                result = {"missing_result": True}

        forbidden = forbidden_paths_since(pre_sha, task, thresholds, repo_root)
        if forbidden:
            print(
                "forbidden paths modified by the iteration: "
                + ", ".join(forbidden),
                file=sys.stderr,
            )
            result = {"forbidden_paths": forbidden}

        verification = None
        if (
            thresholds.get("verify_iteration", True)
            and not result.get("missing_result")
            and not forbidden
        ):
            changed = changed_paths_since(pre_sha, repo_root)
            verification = run_verification(
                repo_root,
                task,
                pre_sha=pre_sha,
                changed_paths=changed,
            )
            computed_failure = 0.0 if verification["passed"] else 1.0
            claimed = result.get("test_failure_rate")
            mismatch = (
                isinstance(claimed, (int, float))
                and not isinstance(claimed, bool)
                and abs(float(claimed) - computed_failure) > 1e-9
            )
            result["computed_test_failure_rate"] = computed_failure
            result["test_failure_rate"] = computed_failure
            if not verification["passed"]:
                result["verification_failed"] = True
                result["verification_failed_checks"] = verification["failed_checks"]
                print(
                    "independent verification failed: "
                    + ", ".join(verification["failed_checks"]),
                    file=sys.stderr,
                )
            if mismatch:
                result["verification_mismatch"] = True
                print(
                    "agent test_failure_rate "
                    f"{float(claimed):.3f} != computed {computed_failure:.3f}",
                    file=sys.stderr,
                )
                append_log(
                    args.log,
                    "verification",
                    "agent/computed mismatch",
                    [
                        f"- Task: {task_id}",
                        f"- Iteration: {iteration}",
                        f"- Claimed test_failure_rate: {float(claimed):.3f}",
                        f"- Computed test_failure_rate: {computed_failure:.3f}",
                        "- Follow-up: treat as a failed iteration; inspect the "
                        "verification details.",
                    ],
                )

        status = task_status_from_result(result)
        if status == "done" and verification is not None and not verification["passed"]:
            status = None
        if status is not None:
            update_task_status(args.tasks, task_id, status)

        outcome = apply_iteration_result(state, result, thresholds)
        state = outcome["state"]

        if outcome["action"] == "halt":
            save_yaml(args.state, state)
            body = [
                f"- Phase before/after: {outcome['from_phase']} -> {outcome['to_phase']}",
                f"- Trigger: {'; '.join(outcome['breaches'])}",
                "- Failed scope: iteration",
                f"- Restored checkpoint: {state.get('last_checkpoint') or 'none'}",
                "- Preserved state: none",
                "- Affected paths: wiki/phase.yaml, wiki/log.md",
                "- Follow-up: inspect the failing iteration; rerun after fixing.",
            ]
            if forbidden:
                body.insert(
                    3, f"- Forbidden paths: {', '.join(forbidden)}"
                )
            if verification is not None and not verification["passed"]:
                for name in verification["failed_checks"]:
                    details = verification["checks"][name].get("details") or []
                    for detail in details[:5]:
                        body.append(f"- Verification ({name}): {detail}")
            append_log(args.log, "incident", "threshold halt", body)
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

        if not create_checkpoint(iteration, repo_root):
            save_yaml(args.state, state)
            return 1
        state["last_checkpoint"] = f"checkpoint/iter-{iteration}"
        save_yaml(args.state, state)

    print(f"\nLoop complete: Phase {state['phase']}, {max_iterations} iteration(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
