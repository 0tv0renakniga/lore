#!/usr/bin/env python3
"""Refresh target provenance in ``graph/pilot_scope.yaml``.

Only rewrites ``last_bootstrap`` when the target commit SHA changes.
If ``--date`` is given, it is always honoured; otherwise the existing date
is preserved across re-runs (only set to today on the very first run when
no date line exists yet).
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
    """Update provenance keys and return (target_repo, commit, date).

    ``last_bootstrap`` is refreshed only when the commit SHA changes,
    or when ``--date`` (passed as ``last_bootstrap``) is explicitly given.
    """
    path = Path(scope_path)
    text = path.read_text(encoding="utf-8")
    data = yaml.safe_load(text) or {}
    repo = target_repo or data.get("target_repo")
    if not repo:
        raise SystemExit("no target_repo in scope and no --target")
    commit = target_commit(str(repo))

    # Base date: user-supplied overrides everything; otherwise keep existing
    # or default to today on first run.
    base_date = last_bootstrap if last_bootstrap is not None else None

    # Check whether the target_commit line already exists and what it says
    existing_commit_sha = None
    for line in text.splitlines():
        m = re.match(r"\s*target_commit:\s*(\S+)", line.strip())
        if m:
            existing_commit_sha = m.group(1)
            break

    changed = False
    updated = text

    # Always rewrite target_commit (ensures we always have a known SHA)
    updated = re.sub(
        r"(?m)^\s*target_commit:\s*.*$",
        lambda m: f"target_commit: {commit}",
        updated,
        count=1,
    )

    # Decide what to do with last_bootstrap
    if base_date is not None:
        # --date was given: always use it
        updated = re.sub(
            r"(?m)^\s*last_bootstrap:\s*.*$",
            lambda m: f"last_bootstrap: \"{base_date}\"",
            updated,
            count=1,
        )
        changed = True
    elif existing_commit_sha is not None and existing_commit_sha == commit:
        # Commit unchanged and no --date given: preserve the existing date line
        # (don't rewrite it).  If there is no last_bootstrap line, set today's.
        if not re.search(r"(?m)^\s*last_bootstrap:\s*", updated):
            updated = re.sub(
                r"(?m)^\s*last_bootstrap:\s*.*$",
                lambda m: f"last_bootstrap: \"{datetime.now(timezone.utc).strftime('%Y-%m-%d')}\"",
                updated,
                count=1,
            )
            changed = True
        # else: leave the existing line exactly as-is
    else:
        # Commit changed: always set last_bootstrap to today
        updated = re.sub(
            r"(?m)^\s*last_bootstrap:\s*.*$",
            lambda m: f"last_bootstrap: \"{datetime.now(timezone.utc).strftime('%Y-%m-%d')}\"",
            updated,
            count=1,
        )
        changed = True

    # If target_commit was missing entirely, add the provenance block
    if not re.search(r"(?m)^\s*target_commit:\s*", updated):
        updated = updated.rstrip("\n") + (
            "\n\nprovenance:\n"
            f"  target_repo: {repo}\n"
            f"  target_commit: {commit}\n"
            f'  last_bootstrap: "{datetime.now(timezone.utc).strftime("%Y-%m-%d")}"\n'
        )
        changed = True

    if changed:
        path.write_text(updated, encoding="utf-8")
    else:
        path.touch()
    return str(repo), commit, base_date or datetime.now(timezone.utc).strftime("%Y-%m-%d")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Refresh target graph provenance")
    parser.add_argument("--scope", default="graph/pilot_scope.yaml")
    parser.add_argument("--target", default=None, help="Override target repository path")
    parser.add_argument("--date", default=None, help="Force last_bootstrap date")
    args = parser.parse_args(argv)

    repo, commit, date = update_scope(args.scope, args.target, args.date)
    print(f"provenance: {repo} @ {commit} (last_bootstrap {date})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
