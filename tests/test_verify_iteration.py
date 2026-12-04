"""Tests for scripts/verify_iteration.py: independent, computed verification."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import scripts.verify_iteration as verify_module  # noqa: E402
from scripts.loop import main  # noqa: E402
from scripts.verify_iteration import verify_iteration  # noqa: E402

TASK = {
    "id": "T001",
    "scope": "test_codebase_clones/LANLGeoMag/AE8",
    "read_only": True,
    "required_page_glob": "wiki/pages/observations/*.md",
    "required_symbols": ["AE8_AP8_Flux", "TRARA1", "TRARA2"],
}

TARGET_TEXT = (
    "header\n"
    "void TRARA1( int DESCR[], int MAP[], double FL );\n"
    "double TRARA2( int MAP[], int IL, int IB, double FISTEP );\n"
    "double AE8_AP8_Flux( double L, double BB0, int MODEL );\n"
)

GOOD_PAGE = """---
title: "AE8 symbol relationships"
repeat_count: 3
first_seen: "2026-12-04T10:00:00+00:00"
last_seen: "2026-12-04T10:00:00+00:00"
evidence: ["test_codebase_clones/LANLGeoMag/AE8/Lgm_AE8_AP8.h:2"]
scope: "descriptive"
status: "observed"
---

`AE8_AP8_Flux` is declared at test_codebase_clones/LANLGeoMag/AE8/Lgm_AE8_AP8.h:4.

`TRARA1` is declared at test_codebase_clones/LANLGeoMag/AE8/Lgm_AE8_AP8.h:2.

`TRARA2` is declared at test_codebase_clones/LANLGeoMag/AE8/Lgm_AE8_AP8.h:3.
"""


def make_repo(tmp_path, page_text=GOOD_PAGE):
    repo = tmp_path / "repo"
    target_dir = repo / "test_codebase_clones" / "LANLGeoMag" / "AE8"
    pages_dir = repo / "wiki" / "pages" / "observations"
    target_dir.mkdir(parents=True)
    pages_dir.mkdir(parents=True)
    target = target_dir / "Lgm_AE8_AP8.h"
    target.write_text(TARGET_TEXT, encoding="utf-8")
    page = pages_dir / "ae8.md"
    page.write_text(page_text, encoding="utf-8")
    return repo, page


def patch_commands(monkeypatch, graph=True, pytest=True):
    monkeypatch.setattr(
        verify_module, "graph_check", lambda repo_root: {"passed": graph, "details": []}
    )
    monkeypatch.setattr(
        verify_module, "pytest_check", lambda repo_root: {"passed": pytest, "details": []}
    )


def run_verify(repo, page, monkeypatch, graph=True, pytest=True):
    patch_commands(monkeypatch, graph=graph, pytest=pytest)
    return verify_iteration(
        repo,
        TASK,
        changed_paths=[str(page.relative_to(repo))],
    )


def test_good_page_passes(tmp_path, monkeypatch):
    repo, page = make_repo(tmp_path)
    result = run_verify(repo, page, monkeypatch)
    assert result["passed"], result
    assert result["failed_checks"] == []


def test_bad_citation_line_is_rejected(tmp_path, monkeypatch):
    page_text = GOOD_PAGE.replace("Lgm_AE8_AP8.h:2", "Lgm_AE8_AP8.h:999")
    repo, page = make_repo(tmp_path, page_text)
    result = run_verify(repo, page, monkeypatch)
    assert not result["passed"]
    assert "citations" in result["failed_checks"]
    assert any("out of range" in detail for detail in result["checks"]["citations"]["details"])


def test_missing_symbol_is_rejected(tmp_path, monkeypatch):
    page_text = GOOD_PAGE.replace("`TRARA1` is declared", "`TRARAX` is declared")
    repo, page = make_repo(tmp_path, page_text)
    result = run_verify(repo, page, monkeypatch)
    assert not result["passed"]
    assert "task" in result["failed_checks"]
    assert any("TRARA1" in detail for detail in result["checks"]["task"]["details"])


def test_malformed_front_matter_is_rejected(tmp_path, monkeypatch):
    page_text = GOOD_PAGE.replace("---\n", "", 1)
    repo, page = make_repo(tmp_path, page_text)
    result = run_verify(repo, page, monkeypatch)
    assert not result["passed"]
    assert "schema" in result["failed_checks"]


def test_quote_mismatch_is_rejected(tmp_path, monkeypatch):
    page_text = GOOD_PAGE.replace(
        "`TRARA1` is declared at test_codebase_clones/LANLGeoMag/AE8/Lgm_AE8_AP8.h:2.",
        "`void NOT_TRARA1( int DESCR[] );` at "
        "test_codebase_clones/LANLGeoMag/AE8/Lgm_AE8_AP8.h:2.",
    )
    repo, page = make_repo(tmp_path, page_text)
    result = run_verify(repo, page, monkeypatch)
    assert not result["passed"]
    assert "citations" in result["failed_checks"]
    assert any("quoted text" in detail for detail in result["checks"]["citations"]["details"])


def git(repo, *args):
    result = subprocess.run(
        ["git", *args], cwd=str(repo), capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def make_loop_repo(tmp_path, page_text):
    repo = tmp_path / "loop_repo"
    (repo / "test_codebase_clones" / "LANLGeoMag" / "AE8").mkdir(parents=True)
    (
        repo / "test_codebase_clones" / "LANLGeoMag" / "AE8" / "Lgm_AE8_AP8.h"
    ).write_text(TARGET_TEXT, encoding="utf-8")
    (repo / "wiki" / "pages" / "observations").mkdir(parents=True)
    (repo / "wiki" / "iterations").mkdir(parents=True)
    (repo / "tasks").mkdir()

    (repo / "phase.yaml").write_text(
        yaml.safe_dump(
            {
                "phase": 1,
                "iteration": 0,
                "consecutive_clean_iterations": 0,
                "verified_promotions": 0,
                "last_checkpoint": "checkpoint/bootstrap",
                "last_demotion": None,
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    thresholds = {
        "max_iterations": {"phase_1": 10},
        "phase_1_to_2_gate": 3,
        "phase_2_to_3_gate": 5,
        "test_failure_rate_halt": 0.2,
        "new_contradiction_halt": 2,
        "promotion_reverify_halt": 3,
        "agent_command": ["python", "agent.py", "{prompt_file}", "{iteration}"],
        "iteration_timeout_seconds": 30,
        "verify_iteration": True,
        "protected_paths": ["test_codebase_clones/", "src/", "scripts/"],
    }
    (repo / "loop_thresholds.yaml").write_text(
        yaml.safe_dump(thresholds, sort_keys=False), encoding="utf-8"
    )
    (repo / "log.md").write_text("# Log\n", encoding="utf-8")
    (repo / "questions.md").write_text(
        "# Questions\n\n## Blocking\n\n_(none)_\n", encoding="utf-8"
    )
    (repo / "tasks" / "queue.yaml").write_text(
        yaml.safe_dump(
            {
                "tasks": [
                    {
                        "id": "T001",
                        "title": "AE8 symbols",
                        "intent_keywords": ["AE8"],
                        "scope": "test_codebase_clones/LANLGeoMag/AE8",
                        "read_only": True,
                        "status": "pending",
                        "required_page_glob": "wiki/pages/observations/*.md",
                        "required_symbols": ["AE8_AP8_Flux", "TRARA1", "TRARA2"],
                        "acceptance": "- done\n",
                    }
                ]
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (repo / "iteration.md").write_text(
        "# Iteration {iteration}\nTask: {task_id}\n", encoding="utf-8"
    )
    (repo / "agent.py").write_text(
        "import json, sys\n"
        "from pathlib import Path\n"
        "prompt = Path(sys.argv[1])\n"
        "iteration = int(sys.argv[2])\n"
        f"Path('wiki/pages/observations/ae8.md').write_text({page_text!r})\n"
        "(prompt.parent / f'iter-{iteration}-result.json').write_text(json.dumps({\n"
        "    'test_failure_rate': 0.0, 'new_contradictions': 0,\n"
        "    'promotion_reverify_failures': 0, 'verified_promotions': 0,\n"
        "    'summary': 'wrote a page', 'status': 'done',\n"
        "}))\n",
        encoding="utf-8",
    )
    git(repo, "init", "-q")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "user.name", "Test")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "initial")
    return repo


def test_loop_keeps_task_pending_when_verification_fails(tmp_path, monkeypatch):
    bad_page = GOOD_PAGE.replace("Lgm_AE8_AP8.h:2", "Lgm_AE8_AP8.h:999")
    repo = make_loop_repo(tmp_path, bad_page)
    patch_commands(monkeypatch)

    code = main(
        [
            "--max-iterations",
            "1",
            "--repo-root",
            str(repo),
            "--state",
            str(repo / "phase.yaml"),
            "--thresholds",
            str(repo / "loop_thresholds.yaml"),
            "--log",
            str(repo / "log.md"),
            "--questions",
            str(repo / "questions.md"),
            "--tasks",
            str(repo / "tasks" / "queue.yaml"),
            "--prompt-template",
            str(repo / "iteration.md"),
            "--prompt-dir",
            str(repo / "wiki" / "iterations"),
        ]
    )
    assert code == 1
    tasks = yaml.safe_load((repo / "tasks" / "queue.yaml").read_text(encoding="utf-8"))
    assert tasks["tasks"][0]["status"] == "pending"
    log = (repo / "log.md").read_text(encoding="utf-8")
    assert "independent verification failed" in log
    assert "out of range" in log
