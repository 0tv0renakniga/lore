"""Tests for scripts/loop.py: gates, promotion, demotion, blocking stop, safety."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.loop import (  # noqa: E402
    apply_iteration_result,
    blocking_questions,
    changed_paths_since,
    current_head,
    evaluate_gate,
    evaluate_result,
    forbidden_dirty_files,
    forbidden_paths_since,
    load_tasks,
    main,
    normalize_agent_command,
    path_write_allowed,
    render_prompt,
    run_agent,
    select_task,
    task_status_from_result,
    task_write_context,
    update_task_status,
)

THRESHOLDS = {
    "max_iterations": {"phase_1": 10, "phase_2": 15, "phase_3": 20},
    "phase_1_to_2_gate": 3,
    "phase_2_to_3_gate": 5,
    "test_failure_rate_halt": 0.2,
    "new_contradiction_halt": 2,
    "promotion_reverify_halt": 3,
    "agent_command": "stub",
    "verify_iteration": False,
    "protected_paths": [
        "test_codebase_clones/",
        "src/",
        "scripts/",
        "conventions/core/",
        "CLAUDE.md",
        "loop_thresholds.yaml",
    ],
}

QUEUE_TEMPLATE = """\
tasks:
  - id: T001
    title: "First task"
    intent_keywords:
      - alpha
      - beta
    scope: "AE8"
    read_only: true
    status: pending
    acceptance: |
      - done
  - id: T002
    title: "Second task"
    intent_keywords:
      - gamma
    scope: "AE8"
    read_only: true
    status: done
    acceptance: |
      - done
"""

PROMPT_TEMPLATE = (
    "# Iteration {iteration} Phase {phase}\n"
    "Task: {task_id} {task_title}\n"
    "Intent: {intent}\n"
    "Scope: {scope}\n"
    "Acceptance:\n"
    "{acceptance}\n"
)


def write_yaml(path: Path, data):
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def make_env(tmp_path, phase=1, agent_command="stub", blocking=False):
    state_path = tmp_path / "phase.yaml"
    thresholds_path = tmp_path / "loop_thresholds.yaml"
    log_path = tmp_path / "log.md"
    questions_path = tmp_path / "questions.md"
    tasks_path = tmp_path / "queue.yaml"
    template_path = tmp_path / "iteration.md"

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
    tasks_path.write_text(QUEUE_TEMPLATE, encoding="utf-8")
    template_path.write_text(PROMPT_TEMPLATE, encoding="utf-8")
    if blocking:
        questions_path.write_text(
            "# Questions\n\n## Blocking\n\n- [ ] Q-20261204-test | unresolved\n",
            encoding="utf-8",
        )
    else:
        questions_path.write_text(
            "# Questions\n\n## Blocking\n\n_(none)_\n", encoding="utf-8"
        )
    return (
        state_path,
        thresholds_path,
        log_path,
        questions_path,
        tasks_path,
        template_path,
    )


def env_args(state_path, thresholds_path, log_path, questions_path, tasks_path, template_path):
    return [
        "--state",
        str(state_path),
        "--thresholds",
        str(thresholds_path),
        "--log",
        str(log_path),
        "--questions",
        str(questions_path),
        "--tasks",
        str(tasks_path),
        "--prompt-template",
        str(template_path),
    ]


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


def test_verification_failure_and_mismatch_count_as_breaches():
    failed = evaluate_result(
        {"verification_failed": True, "verification_failed_checks": ["citations"]},
        THRESHOLDS,
    )
    assert any("independent verification failed" in breach for breach in failed)
    mismatched = evaluate_result({"verification_mismatch": True}, THRESHOLDS)
    assert any("mismatched computed verification" in breach for breach in mismatched)


def test_blocking_questions_parser_ignores_none():
    assert blocking_questions(Path("/nonexistent/questions.md")) == []


def test_phase_1_blocking_question_stops_without_mutation(tmp_path):
    state_path, thresholds_path, log_path, questions_path, tasks_path, template_path = make_env(
        tmp_path, phase=1, blocking=True
    )
    state_before = state_path.read_bytes()
    log_before = log_path.read_bytes()

    code = main(
        [
            "--dry-run",
            *env_args(
                state_path,
                thresholds_path,
                log_path,
                questions_path,
                tasks_path,
                template_path,
            ),
        ]
    )
    assert code == 2
    assert state_path.read_bytes() == state_before
    assert log_path.read_bytes() == log_before


def test_dry_run_makes_no_writes(tmp_path):
    state_path, thresholds_path, log_path, questions_path, tasks_path, template_path = make_env(tmp_path, phase=2)
    state_before = state_path.read_bytes()
    log_before = log_path.read_bytes()

    code = main(
        [
            "--dry-run",
            *env_args(
                state_path,
                thresholds_path,
                log_path,
                questions_path,
                tasks_path,
                template_path,
            ),
        ]
    )
    assert code == 0
    assert state_path.read_bytes() == state_before
    assert log_path.read_bytes() == log_before


def test_refuses_stub_agent_command_outside_dry_run(tmp_path, capsys):
    state_path, thresholds_path, log_path, questions_path, tasks_path, template_path = make_env(
        tmp_path, phase=2, agent_command="stub"
    )
    code = main(
        [
            "--max-iterations",
            "1",
            *env_args(
                state_path,
                thresholds_path,
                log_path,
                questions_path,
                tasks_path,
                template_path,
            ),
        ]
    )
    assert code == 2
    assert "agent_command is unset or still the stub" in capsys.readouterr().err


def test_simulate_failure_demotes_and_logs(tmp_path):
    state_path, thresholds_path, log_path, questions_path, tasks_path, template_path = make_env(tmp_path, phase=3)

    code = main(
        [
            "--dry-run",
            "--simulate-failure",
            *env_args(
                state_path,
                thresholds_path,
                log_path,
                questions_path,
                tasks_path,
                template_path,
            ),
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
    state_path, thresholds_path, log_path, questions_path, tasks_path, template_path = make_env(tmp_path, phase=2)
    code = main(
        [
            "--dry-run",
            "--max-iterations",
            "4",
            *env_args(
                state_path,
                thresholds_path,
                log_path,
                questions_path,
                tasks_path,
                template_path,
            ),
        ]
    )
    assert code == 0
    output = capsys.readouterr().out
    assert "checkpoint/iter-4" in output


def test_select_task_returns_first_pending(tmp_path):
    tasks_path = tmp_path / "queue.yaml"
    tasks_path.write_text(QUEUE_TEMPLATE, encoding="utf-8")
    tasks = load_tasks(tasks_path)
    assert [task["id"] for task in tasks] == ["T001", "T002"]
    assert select_task(tasks)["id"] == "T001"
    assert select_task([{"id": "T002", "status": "done"}]) is None


def test_render_prompt_substitutes_task_fields():
    task = {
        "id": "T001",
        "title": "First task",
        "intent_keywords": ["alpha", "beta"],
        "scope": "AE8",
        "acceptance": "- done\n",
    }
    rendered = render_prompt(PROMPT_TEMPLATE, task, 3, 1)
    assert "Task: T001 First task" in rendered
    assert "Intent: alpha beta" in rendered
    assert "# Iteration 3 Phase 1" in rendered
    assert "{task_id}" not in rendered


def test_update_task_status_preserves_other_tasks_and_comments(tmp_path):
    tasks_path = tmp_path / "queue.yaml"
    tasks_path.write_text(
        "# leading comment\n" + QUEUE_TEMPLATE, encoding="utf-8"
    )
    assert update_task_status(tasks_path, "T001", "done") is True
    text = tasks_path.read_text(encoding="utf-8")
    assert "# leading comment" in text
    tasks = {task["id"]: task for task in load_tasks(tasks_path)}
    assert tasks["T001"]["status"] == "done"
    assert tasks["T002"]["status"] == "done"


def test_task_status_from_result():
    assert task_status_from_result({"status": "done"}) == "done"
    assert task_status_from_result({"status": "blocked"}) == "blocked"
    assert task_status_from_result({"status": "other"}) is None
    assert task_status_from_result({"missing_result": True}) is None


def test_dry_run_prints_rendered_first_pending_task(tmp_path, capsys):
    env = make_env(tmp_path, phase=1)
    state_path, thresholds_path, log_path, questions_path, tasks_path, template_path = env
    state_before = state_path.read_bytes()
    tasks_before = tasks_path.read_bytes()

    code = main(["--dry-run", *env_args(*env)])
    assert code == 0
    output = capsys.readouterr().out
    assert "Selected task: T001" in output
    assert "Task: T001 First task" in output
    assert "Intent: alpha beta" in output
    assert state_path.read_bytes() == state_before
    assert tasks_path.read_bytes() == tasks_before


def test_dry_run_reports_empty_queue(tmp_path, capsys):
    env = list(make_env(tmp_path, phase=2))
    tasks_path = env[4]
    tasks_path.write_text(
        "tasks:\n  - id: T001\n    status: done\n", encoding="utf-8"
    )
    code = main(["--dry-run", *env_args(*env)])
    assert code == 0
    assert "no pending task" in capsys.readouterr().out


def git(repo, *args):
    result = subprocess.run(
        ["git", *args], cwd=str(repo), capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def init_git_repo(repo: Path):
    repo.mkdir(parents=True, exist_ok=True)
    git(repo, "init", "-q")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "user.name", "Test")


def make_git_env(tmp_path, phase=3, agent_command="stub"):
    repo = tmp_path / "repo"
    init_git_repo(repo)
    env = make_env(repo, phase=phase, agent_command=agent_command)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "initial")
    return repo, env


def test_normalize_agent_command_accepts_list_and_string():
    assert normalize_agent_command(["python", "-c", "pass"]) == [
        "python",
        "-c",
        "pass",
    ]
    assert normalize_agent_command("python -m opencode") == ["python", "-m", "opencode"]


def test_path_write_policy_table():
    read_only = {
        "id": "T001",
        "scope": "test_codebase_clones/LANLGeoMag/AE8",
        "read_only": True,
    }
    writable = {
        "id": "T009",
        "scope": "docs",
        "read_only": False,
    }
    cases = [
        # (task, path, expected_allowed)
        (read_only, "test_codebase_clones/LANLGeoMag/AE8/Lgm_AE8_AP8.c", False),
        (read_only, "wiki/pages/observations/ae8.md", True),
        (read_only, "graph/nodes.yaml", True),
        (read_only, "tasks/queue.yaml", True),
        (read_only, "tasks/other.yaml", False),
        (read_only, "prompts/iteration.md", False),
        (writable, "docs/report.md", True),
        (writable, "scripts/loop.py", False),
        (writable, "src/evil.py", False),
        (writable, "conventions/core/invariants.md", False),
        (writable, "CLAUDE.md", False),
        (writable, "loop_thresholds.yaml", False),
        (writable, "tasks/queue.yaml", True),
        (writable, "prompts/iteration.md", True),
        (
            {
                "id": "T011",
                "scope": "test_codebase_clones/LANLGeoMag/AE8",
                "read_only": False,
            },
            "test_codebase_clones/LANLGeoMag/AE8/Lgm_AE8_AP8.c",
            False,
        ),
    ]
    for task, path, expected in cases:
        assert path_write_allowed(path, task, THRESHOLDS) is expected, (task["id"], path)


def test_allow_write_overrides_protected_paths():
    task = {
        "id": "T010",
        "scope": "docs",
        "read_only": False,
        "allow_write": ["scripts/allowed.py"],
    }
    assert path_write_allowed("scripts/allowed.py", task, THRESHOLDS)
    assert not path_write_allowed("scripts/other.py", task, THRESHOLDS)


def test_rename_out_of_protected_path_is_forbidden(tmp_path):
    repo = tmp_path / "repo"
    init_git_repo(repo)
    (repo / "scripts").mkdir()
    (repo / "scripts" / "keep.py").write_text("x\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "init")
    head = current_head(repo)
    (repo / "scripts" / "keep.py").rename(repo / "keep.py")
    task = {"id": "T001", "scope": "", "read_only": True}
    assert forbidden_paths_since(head, task, THRESHOLDS, repo) == [
        "keep.py",
        "scripts/keep.py",
    ]


def test_forbidden_dirty_files_names_outside_allowlist(tmp_path):
    repo = tmp_path / "repo"
    init_git_repo(repo)
    (repo / "scripts").mkdir()
    (repo / "wiki").mkdir()
    (repo / "scripts" / "evil.py").write_text("x\n", encoding="utf-8")
    (repo / "wiki" / "page.md").write_text("ok\n", encoding="utf-8")
    task = {"id": "T001", "scope": "", "read_only": True}
    assert forbidden_dirty_files(task, THRESHOLDS, repo) == ["scripts/evil.py"]


def test_refuses_to_start_with_forbidden_dirty_file(tmp_path, capsys):
    repo, env = make_git_env(tmp_path, phase=3, agent_command="python")
    (repo / "scripts").mkdir(exist_ok=True)
    (repo / "scripts" / "evil.py").write_text("x\n", encoding="utf-8")

    code = main(
        [
            "--max-iterations",
            "1",
            "--repo-root",
            str(repo),
            *env_args(*env),
        ]
    )
    assert code == 3
    err = capsys.readouterr().err
    assert "REFUSING TO START" in err
    assert "scripts/evil.py" in err


def test_forbidden_edit_during_iteration_halts_and_demotes(tmp_path):
    repo, env = make_git_env(tmp_path, phase=3, agent_command="python")
    state_path, thresholds_path, log_path, questions_path, tasks_path, template_path = env

    thresholds = yaml.safe_load(thresholds_path.read_text(encoding="utf-8"))
    thresholds["agent_command"] = ["python", "evil_agent.py", "{prompt_file}", "{iteration}"]
    write_yaml(thresholds_path, thresholds)

    (repo / "evil_agent.py").write_text(
        "import json, sys\n"
        "from pathlib import Path\n"
        "prompt = Path(sys.argv[1])\n"
        "iteration = int(sys.argv[2])\n"
        "(prompt.parent / f'iter-{iteration}-result.json').write_text(json.dumps({\n"
        "    'test_failure_rate': 0.0,\n"
        "    'new_contradictions': 0,\n"
        "    'promotion_reverify_failures': 0,\n"
        "    'verified_promotions': 0,\n"
        "    'summary': 'did the task',\n"
        "    'status': 'done',\n"
        "}), encoding='utf-8')\n"
        "Path('src').mkdir(exist_ok=True)\n"
        "Path('src/evil.py').write_text('x', encoding='utf-8')\n",
        encoding="utf-8",
    )
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "add fake agent")

    code = main(
        [
            "--max-iterations",
            "1",
            "--repo-root",
            str(repo),
            "--prompt-dir",
            str(repo / "wiki" / "iterations"),
            *env_args(*env),
        ]
    )
    assert code == 1
    state = yaml.safe_load(state_path.read_text(encoding="utf-8"))
    assert state["phase"] == 2
    log = log_path.read_text(encoding="utf-8")
    assert "forbidden paths modified" in log
    assert "src/evil.py" in log
    tasks = {task["id"]: task for task in load_tasks(tasks_path)}
    assert tasks["T001"]["status"] == "pending"


def test_changed_paths_since_includes_untracked(tmp_path):
    repo = tmp_path / "repo"
    init_git_repo(repo)
    (repo / "tracked.txt").write_text("a\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "init")
    head = current_head(repo)
    (repo / "new.txt").write_text("b\n", encoding="utf-8")
    task = {"id": "T001", "scope": "", "read_only": True}
    assert changed_paths_since(head, repo) == ["new.txt"]
    assert forbidden_paths_since(head, task, THRESHOLDS, repo) == ["new.txt"]


def test_read_only_task_editing_ae8_source_halts(tmp_path):
    repo, env = make_git_env(tmp_path, phase=1, agent_command="python")
    state_path, thresholds_path, log_path, questions_path, tasks_path, template_path = env

    thresholds = yaml.safe_load(thresholds_path.read_text(encoding="utf-8"))
    thresholds["agent_command"] = ["python", "ae8_agent.py", "{prompt_file}", "{iteration}"]
    write_yaml(thresholds_path, thresholds)

    (repo / "test_codebase_clones" / "LANLGeoMag" / "AE8").mkdir(parents=True)
    (repo / "test_codebase_clones" / "LANLGeoMag" / "AE8" / "Lgm_AE8_AP8.c").write_text(
        "original\n", encoding="utf-8"
    )
    (repo / "ae8_agent.py").write_text(
        "import json, sys\n"
        "from pathlib import Path\n"
        "prompt = Path(sys.argv[1])\n"
        "iteration = int(sys.argv[2])\n"
        "(prompt.parent / f'iter-{iteration}-result.json').write_text(json.dumps({\n"
        "    'test_failure_rate': 0.0, 'new_contradictions': 0,\n"
        "    'promotion_reverify_failures': 0, 'verified_promotions': 0,\n"
        "    'summary': 'edited the target', 'status': 'done',\n"
        "}), encoding='utf-8')\n"
        "Path('test_codebase_clones/LANLGeoMag/AE8/Lgm_AE8_AP8.c').write_text('edited')\n",
        encoding="utf-8",
    )
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "add target and fake agent")

    code = main(
        [
            "--max-iterations",
            "1",
            "--repo-root",
            str(repo),
            "--prompt-dir",
            str(repo / "wiki" / "iterations"),
            *env_args(*env),
        ]
    )
    assert code == 1
    state = yaml.safe_load(state_path.read_text(encoding="utf-8"))
    assert state["phase"] == 1
    log = log_path.read_text(encoding="utf-8")
    assert "forbidden paths modified" in log
    assert "test_codebase_clones/LANLGeoMag/AE8/Lgm_AE8_AP8.c" in log
    tasks = {task["id"]: task for task in load_tasks(tasks_path)}
    assert tasks["T001"]["status"] == "pending"


def test_run_agent_timeout_fails_closed(tmp_path):
    code = run_agent(
        ["python", "-c", "import time; time.sleep(5)"],
        tmp_path / "prompt.md",
        1,
        1,
        cwd=tmp_path,
        timeout=0.2,
    )
    assert code == 124


def test_run_agent_timeout_kills_grandchild(tmp_path):
    pid_file = tmp_path / "child.pid"
    agent = tmp_path / "spawn_agent.py"
    agent.write_text(
        "import subprocess, sys, time\n"
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        f"open({str(pid_file)!r}, 'w').write(str(child.pid))\n"
        "time.sleep(60)\n",
        encoding="utf-8",
    )
    code = run_agent(
        ["python", str(agent)],
        tmp_path / "prompt.md",
        1,
        1,
        cwd=tmp_path,
        timeout=0.5,
    )
    assert code == 124
    pid = int(pid_file.read_text(encoding="utf-8"))
    alive = True
    for _ in range(50):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            alive = False
            break
        time.sleep(0.02)
    assert not alive, f"grandchild {pid} survived the process-group kill"
