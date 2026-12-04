#!/usr/bin/env python3
"""Quick-and-dirty local gitingest replacement.

Two modes:

1. Tree summary (default): human-readable directory/file tree using the
   ``tree`` CLI. Requires ``tree`` to be installed.
2. Content dump (``--content``): parser-ready ``File: <path>`` dump consumed
   by ``scripts/bootstrap_graph.py``. This mode is pure Python and does not
   need ``tree``.

Examples:
    python utils/qad_gitingest.py test_codebase_clones/LANLGeoMag docs/tree.md
    python utils/qad_gitingest.py --content \
        --scope-file graph/pilot_scope.yaml \
        --root test_codebase_clones/LANLGeoMag \
        -o /tmp/opencode/AE8_dump.txt
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

DELIMITER = "=" * 64

EXCLUDED_DIRS = {
    ".git", ".hg", ".svn", ".venv", "venv", "env", "node_modules",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox",
    ".nox", "build", "dist", "coverage", "htmlcov", "vendor", "vendors",
    "generated", "gen",
}
EXCLUDED_EXTENSIONS = {
    ".7z", ".a", ".avi", ".bin", ".bmp", ".bz2", ".class", ".dll", ".dylib",
    ".eot", ".exe", ".gif", ".gz", ".ico", ".jar", ".jpeg", ".jpg", ".mp3",
    ".mp4", ".o", ".otf", ".pdf", ".png", ".pyc", ".so", ".tar", ".tgz",
    ".ttf", ".wav", ".webm", ".webp", ".woff", ".woff2", ".xz", ".zip",
}
SENSITIVE_NAMES = {".env", "credentials", "credentials.json", "id_rsa", "id_dsa", "secrets", "secrets.json"}


def run_tree(args: list[str]) -> str:
    try:
        result = subprocess.run(["tree", *args], capture_output=True, text=True, check=True)
        return result.stdout
    except FileNotFoundError:
        print("Error: `tree` command not found. Install it or use --content.", file=sys.stderr)
        raise SystemExit(1)
    except subprocess.CalledProcessError as error:
        print(f"Error running tree: {error.stderr}", file=sys.stderr)
        raise SystemExit(1)


def tree_mode(dir_path: Path, output_path: Path) -> None:
    project_name = dir_path.name or str(dir_path)
    count_output = run_tree([str(dir_path)]).strip().splitlines()[-1]
    dir_tree = run_tree([str(dir_path), "-d"])
    file_tree = run_tree([str(dir_path), "-f", "--filesfirst"])
    content = (
        f"# {project_name}\n\n"
        "## dir and file count\n"
        f"- {count_output}\n\n"
        "## project trees\n\n"
        "### dirs only\n"
        f"```\n{dir_tree}```\n\n"
        "### files only\n"
        f"```\n{file_tree}```\n"
    )
    output_path.write_text(content, encoding="utf-8")
    print(f"Wrote tree digest to {output_path}")


def scope_paths(scope_file: Path) -> list[str]:
    import yaml

    with open(scope_file, "r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    paths = data.get("pilot_paths", [])
    return [str(path) for path in paths]


def is_excluded(path: Path) -> bool:
    if any(part.lower() in EXCLUDED_DIRS for part in path.parts[:-1]):
        return True
    if path.name.lower() in SENSITIVE_NAMES or path.name.lower().startswith(".env."):
        return True
    return path.suffix.lower() in EXCLUDED_EXTENSIONS


def iter_files(root: Path, includes: list[str]) -> list[Path]:
    files: list[Path] = []
    for include in includes or ["."]:
        target = (root / include).resolve()
        if not target.exists():
            raise SystemExit(f"Error: scoped path does not exist: {target}")
        if target.is_file():
            candidates = [target]
        else:
            candidates = [Path(dirpath) / name for dirpath, _, names in os.walk(target) for name in names]
        for candidate in candidates:
            relative = candidate.relative_to(root)
            if not is_excluded(relative):
                files.append(candidate)
    return sorted(set(files), key=lambda path: path.relative_to(root).as_posix())


def content_mode(root: Path, includes: list[str], output_path: Path, max_bytes: int) -> None:
    files = iter_files(root, includes)
    included: list[str] = []
    skipped: list[tuple[str, str]] = []
    parts: list[str] = []

    for file_path in files:
        relative = file_path.relative_to(root).as_posix()
        try:
            raw = file_path.read_bytes()
        except OSError as error:
            skipped.append((relative, f"unreadable ({error.__class__.__name__})"))
            continue
        if len(raw) > max_bytes:
            skipped.append((relative, f"exceeds max size ({len(raw)} bytes)"))
            continue
        if b"\x00" in raw:
            skipped.append((relative, "binary content"))
            continue
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            skipped.append((relative, "non-UTF-8 content"))
            continue
        included.append(relative)
        parts.append(f"{DELIMITER}\nFile: {relative}\n{DELIMITER}\n{text.rstrip(chr(10))}\n")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(parts), encoding="utf-8")
    print(f"Included files: {len(included)}")
    for relative in included:
        print(f"  INCLUDE  {relative}")
    print(f"Skipped files: {len(skipped)}")
    for relative, reason in skipped:
        print(f"  SKIP     {relative} -- {reason}", file=sys.stderr)
    print(f"Wrote content dump to {output_path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Local gitingest replacement")
    parser.add_argument("repo_path", nargs="?", help="Repository root (tree mode) or with --root")
    parser.add_argument("output_path", nargs="?", help="Output path")
    parser.add_argument("--content", action="store_true", help="Emit a parser-ready content dump")
    parser.add_argument("--root", default=None, help="Repository root for --content")
    parser.add_argument("--scope-file", default=None, help="YAML file with pilot_paths")
    parser.add_argument("--include", action="append", default=[], help="Scoped path (repeatable)")
    parser.add_argument("-o", "--out", default=None, help="Output path for --content")
    parser.add_argument("--max-bytes", type=int, default=512_000)
    args = parser.parse_args(argv)

    if args.content:
        root_value = args.root or args.repo_path
        if not root_value:
            print("Error: --content requires --root or repo_path", file=sys.stderr)
            return 2
        root = Path(root_value).expanduser().resolve()
        if not root.is_dir():
            print(f"Error: repository root is not a directory: {root}", file=sys.stderr)
            return 2
        includes = list(args.include)
        if args.scope_file:
            includes.extend(scope_paths(Path(args.scope_file)))
        output_value = args.out or args.output_path
        if not output_value:
            print("Error: --content requires -o/--out", file=sys.stderr)
            return 2
        content_mode(root, includes, Path(output_value).expanduser().resolve(), args.max_bytes)
        return 0

    if not args.repo_path or not args.output_path:
        print("Usage: qad_gitingest.py <repo> <output> [--content ...]", file=sys.stderr)
        return 2
    tree_mode(Path(args.repo_path).expanduser().resolve(), Path(args.output_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
