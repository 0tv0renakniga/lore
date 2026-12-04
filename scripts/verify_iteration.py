#!/usr/bin/env python3
"""Independently verify one loop iteration's outputs.

This module never trusts the agent's result JSON for pass/fail. It computes:

  - wiki schema validity for new/changed pages under ``wiki/pages/``
  - graph validity (``scripts/validate_graph.py --check-sources``)
  - test suite status (``uv run pytest -q``)
  - citation validity for every ``path:line`` in those pages, including a
    quoted-text check within a +/-3-line window
  - task acceptance: required page glob, required symbols, and at least one
    citation per required symbol

Usage:
    python scripts/verify_iteration.py --task T001 --pre-sha <sha> --json
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.check_wiki_schema import validate_observation_page  # noqa: E402

CITATION_RE = re.compile(
    r"(?<![\w:/])([A-Za-z0-9_][A-Za-z0-9_./-]*[./][A-Za-z0-9_./-]*):(\d+)"
)
QUOTE_RE = re.compile(r"`([^`\n]{8,})`|\"([^\"\n]{8,})\"")
DEFAULT_WINDOW = 3


def git_changed_since(repo_root: Path, sha: str) -> list[str]:
    """Return paths changed since ``sha`` plus untracked files."""
    paths: set[str] = set()
    if sha:
        diff = subprocess.run(
            ["git", "diff", "--name-only", "--no-renames", sha],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            check=False,
        )
        if diff.returncode == 0:
            paths.update(line for line in diff.stdout.splitlines() if line)
    others = subprocess.run(
        ["git", "ls-files", "--others", "--exclude-standard"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=False,
    )
    if others.returncode == 0:
        paths.update(line for line in others.stdout.splitlines() if line)
    return sorted(paths)


def select_pages(
    repo_root: Path, pre_sha: str = "", changed_paths: list[str] | None = None
) -> list[Path]:
    """Return new/changed observation pages, or all pages when no SHA."""
    pages_dir = repo_root / "wiki" / "pages"
    if not pages_dir.is_dir():
        return []
    if changed_paths is None:
        changed_paths = git_changed_since(repo_root, pre_sha) if pre_sha else []
    if not changed_paths:
        return sorted(pages_dir.rglob("*.md"))
    selected: list[Path] = []
    for path in changed_paths:
        candidate = repo_root / path
        if candidate.suffix != ".md":
            continue
        if pages_dir not in candidate.parents:
            continue
        if candidate.is_file():
            selected.append(candidate)
    return sorted(set(selected))


def schema_check(repo_root: Path, pages: list[Path]) -> dict:
    details = []
    for page in pages:
        code, detail = validate_observation_page(repo_root, page)
        if code != "valid":
            details.append(detail)
    return {
        "passed": not details,
        "details": details,
        "pages": [str(page.relative_to(repo_root)) for page in pages],
    }


def find_citations(text: str) -> list[dict]:
    """Return every ``path:line`` citation in the page body."""
    lines = text.splitlines()
    start = 0
    if lines and lines[0].strip() == "---":
        for index in range(1, len(lines)):
            if lines[index].strip() == "---":
                start = index + 1
                break
    citations = []
    for index in range(start, len(lines)):
        line = lines[index]
        for match in CITATION_RE.finditer(line):
            citations.append(
                {
                    "path": match.group(1),
                    "line": int(match.group(2)),
                    "source_line": index + 1,
                    "source_text": line,
                }
            )
    return citations


def resolve_citation_path(
    repo_root: Path, path: str, task_scope: str = ""
) -> Path | None:
    """Resolve a citation against the repo root and the task scope."""
    candidates = [repo_root / path]
    if task_scope:
        scope = repo_root / task_scope
        candidates.append(scope / path)
        candidates.append(scope.parent / path)
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def quotes_on_line(line: str) -> list[str]:
    quotes = []
    for match in QUOTE_RE.finditer(line):
        value = match.group(1) or match.group(2)
        if value:
            quotes.append(value)
    return quotes


def citation_check(
    repo_root: Path,
    pages: list[Path],
    task_scope: str = "",
    window: int = DEFAULT_WINDOW,
) -> dict:
    details = []
    for page in pages:
        text = page.read_text(encoding="utf-8")
        for citation in find_citations(text):
            resolved = resolve_citation_path(repo_root, citation["path"], task_scope)
            label = f"{page.name}: {citation['path']}:{citation['line']}"
            if resolved is None:
                details.append(f"{label}: file not found")
                continue
            lines = resolved.read_text(errors="replace").splitlines()
            if citation["line"] < 1 or citation["line"] > len(lines):
                details.append(
                    f"{label}: line out of range 1..{len(lines)}"
                )
                continue
            line_citations = [
                item
                for item in find_citations(citation["source_text"])
                if item["path"] == citation["path"]
                and item["line"] == citation["line"]
            ]
            quotes = quotes_on_line(citation["source_text"])
            if len(line_citations) == 1 and quotes:
                low = max(1, citation["line"] - window)
                high = min(len(lines), citation["line"] + window)
                window_text = "\n".join(lines[low - 1 : high])
                for quote in quotes:
                    if quote not in window_text:
                        details.append(
                            f"{label}: quoted text {quote!r} not found within "
                            f"+/-{window} lines"
                        )
    return {"passed": not details, "details": details}


def task_check(
    repo_root: Path, task: dict, pages: list[Path]
) -> dict:
    """Check machine-readable acceptance fields on the task."""
    details = []
    page_glob = task.get("required_page_glob")
    if page_glob:
        matches = sorted(repo_root.glob(page_glob))
        if not matches:
            details.append(f"required page glob matched nothing: {page_glob}")
        else:
            known = {page.resolve() for page in pages}
            if not any(match.resolve() in known for match in matches):
                details.append(
                    f"required page glob {page_glob} matched no new/changed page"
                )

    symbols = [str(symbol) for symbol in (task.get("required_symbols") or [])]
    if symbols:
        page_texts = {page: page.read_text(encoding="utf-8") for page in pages}
        for symbol in symbols:
            cited = False
            mentioned = False
            for page, text in page_texts.items():
                lines = text.splitlines()
                for index, line in enumerate(lines):
                    if symbol not in line:
                        continue
                    mentioned = True
                    low = max(0, index - 2)
                    high = min(len(lines), index + 3)
                    if any(
                        CITATION_RE.search(candidate)
                        for candidate in lines[low:high]
                    ):
                        cited = True
                        break
                if cited:
                    break
            if not mentioned:
                details.append(f"required symbol not mentioned: {symbol}")
            elif not cited:
                details.append(f"required symbol has no nearby citation: {symbol}")
    return {"passed": not details, "details": details}


def run_command(repo_root: Path, argv: list[str], timeout: int = 900) -> dict:
    """Run a command and return a pass/fail result."""
    try:
        result = subprocess.run(
            argv,
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as error:
        return {"passed": False, "details": [str(error)], "argv": argv}
    details = []
    if result.returncode != 0:
        output = (result.stdout + result.stderr).strip().splitlines()
        details = output[-10:] or [f"exit code {result.returncode}"]
    return {
        "passed": result.returncode == 0,
        "details": details,
        "argv": argv,
    }


def graph_check(repo_root: Path) -> dict:
    return run_command(
        repo_root, [sys.executable, "scripts/validate_graph.py", "--check-sources"]
    )


def pytest_check(repo_root: Path) -> dict:
    return run_command(repo_root, ["uv", "run", "pytest", "-q"])


def verify_iteration(
    repo_root: str | Path,
    task: dict,
    pre_sha: str = "",
    changed_paths: list[str] | None = None,
    window: int = DEFAULT_WINDOW,
) -> dict:
    """Compute every verification signal for one iteration."""
    root = Path(repo_root)
    pages = select_pages(root, pre_sha, changed_paths)
    checks = {
        "schema": schema_check(root, pages),
        "graph": graph_check(root),
        "pytest": pytest_check(root),
        "citations": citation_check(
            root, pages, str(task.get("scope", "")), window
        ),
        "task": task_check(root, task, pages),
    }
    failures = [name for name, check in checks.items() if not check["passed"]]
    return {
        "passed": not failures,
        "failed_checks": failures,
        "checks": checks,
        "pages": [str(page.relative_to(root)) for page in pages],
    }


def load_task(tasks_path: str | Path, task_id: str) -> dict:
    candidate = Path(tasks_path)
    data = yaml.safe_load(candidate.read_text(encoding="utf-8")) or {}
    for task in data.get("tasks", []) or []:
        if isinstance(task, dict) and task.get("id") == task_id:
            return task
    raise SystemExit(f"task not found: {task_id}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify one loop iteration")
    parser.add_argument("--task", required=True, help="Task id, e.g. T001")
    parser.add_argument("--tasks", default="tasks/queue.yaml")
    parser.add_argument("--repo-root", default=".")
    parser.add_argument("--pre-sha", default="")
    parser.add_argument("--window", type=int, default=DEFAULT_WINDOW)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    task = load_task(args.tasks, args.task)
    result = verify_iteration(
        Path(args.repo_root), task, args.pre_sha, window=args.window
    )
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"verification: {'PASSED' if result['passed'] else 'FAILED'}")
        for name, check in result["checks"].items():
            print(f"  {name}: {'pass' if check['passed'] else 'FAIL'}")
            for detail in check["details"]:
                print(f"    - {detail}")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
