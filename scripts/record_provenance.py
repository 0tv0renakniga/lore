#!/usr/bin/env python3
"""Refresh target provenance in ``graph/pilot_scope.yaml``.

Reads ``target_repo`` from the scope file, resolves the target repository's
current commit with ``git -C <repo> rev-parse HEAD`` (or ``unknown`` when the
target is not a git repository), and updates ``target_commit`` and
``last_bootstrap`` in place without rewriting unrelated lines or comments.

Usage:
    python scripts/record_provenance.py --scope graph/pilot_scope.yaml
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml


def target_commit(repo: str) -> str:
    """Return the target repo's HEAD SHA, or ``unknown``."""
    try:
        result = subprocess.run(
            ["git", "-C", repo, "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return "unknown"
    if result.returncode != 0:
        return "unknown"
    sha = result.stdout.strip()
    return sha or "unknown"


def update_scope(
    scope_path: str | Path,
    target_repo: str | None = None,
    last_bootstrap: str | None = None,
) -> tuple[str, str, str]:
    """Update provenance keys and return (target_repo, commit, date)."""
    path = Path(scope_path)
    text = path.read_text(encoding="utf-8")
    data = yaml.safe_load(text) or {}
    repo = target_repo or data.get("target_repo")
    if not repo:
        raise SystemExit("no target_repo in scope and no --target")
    commit = target_commit(str(repo))
    date = last_bootstrap or datetime.now(timezone.utc).strftime("%Y-%m-%d")

    updated = re.sub(
        r"(?m)^(\s*target_commit:\s*).*$",
        lambda match: match.group(1) + commit,
        text,
        count=1,
    )
    updated = re.sub(
        r"(?m)^(\s*last_bootstrap:\s*).*$",
        lambda match: match.group(1) + f'"{date}"',
        updated,
        count=1,
    )

    if not re.search(r"(?m)^\s*target_commit:\s*", updated):
        updated = updated.rstrip("\n") + (
            "\n\nprovenance:\n"
            f"  target_repo: {repo}\n"
            f"  target_commit: {commit}\n"
            f'  last_bootstrap: "{date}"\n'
        )

    if updated != text:
        path.write_text(updated, encoding="utf-8")
    return str(repo), commit, date


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Refresh target graph provenance")
    parser.add_argument("--scope", default="graph/pilot_scope.yaml")
    parser.add_argument("--target", default=None, help="Override target repository path")
    parser.add_argument("--date", default=None, help="Override last_bootstrap date")
    args = parser.parse_args(argv)

    repo, commit, date = update_scope(args.scope, args.target, args.date)
    print(f"provenance: {repo} @ {commit} (last_bootstrap {date})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
