#!/usr/bin/env python3
"""
create_content_dump.py
----------------------
Create a deterministic, plain-text repository content dump for
scripts/bootstrap_graph.py.

This script is intentionally separate from utils/qad_gitingest.py:
- qad_gitingest.py: human-readable project tree/count summary
- create_content_dump.py: parser-readable source-content dump

Output format:

================================================================
File: relative/path/to/file.py
================================================================
<file contents>

Usage:
    python utils/create_content_dump.py <repo-path> <output-path>

Examples:
    python utils/create_content_dump.py \
        test_codebase_clones/LANLGeoMag \
        /tmp/lanlgeomag-content-dump.txt

    python utils/create_content_dump.py \
        test_codebase_clones/LANLGeoMag \
        /tmp/lanlgeomag-content-dump.txt \
        --max-bytes 524288

    python utils/create_content_dump.py \
        test_codebase_clones/LANLGeoMag \
        /tmp/lanlgeomag-content-dump.txt \
        --dry-run

    python utils/create_content_dump.py --self-test
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


DELIMITER = "=" * 64

# Directories excluded anywhere in a repository path.
EXCLUDED_DIR_NAMES = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",
    ".nox",
    "build",
    "dist",
    "coverage",
    "htmlcov",
    ".coverage",
    "vendor",
    "vendors",
    "generated",
    "gen",
}

# File extensions that are almost certainly binary, compressed, or unsuitable
# for a text dump.
EXCLUDED_EXTENSIONS = {
    ".7z",
    ".a",
    ".avi",
    ".bin",
    ".bmp",
    ".bz2",
    ".class",
    ".dll",
    ".dylib",
    ".eot",
    ".exe",
    ".gif",
    ".gz",
    ".ico",
    ".jar",
    ".jpeg",
    ".jpg",
    ".mp3",
    ".mp4",
    ".o",
    ".otf",
    ".pdf",
    ".png",
    ".pyc",
    ".so",
    ".tar",
    ".tgz",
    ".ttf",
    ".wav",
    ".webm",
    ".webp",
    ".woff",
    ".woff2",
    ".xz",
    ".zip",
}

# Filename patterns that may contain credentials or other sensitive material.
# This is deliberately conservative: skipped files are reported to stderr.
SENSITIVE_FILE_NAMES = {
    ".env",
    ".env.local",
    ".env.production",
    ".env.development",
    ".env.test",
    "credentials",
    "credentials.json",
    "id_rsa",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    "secrets",
    "secrets.json",
}

SENSITIVE_NAME_FRAGMENTS = (
    "credential",
    "secret",
    "private_key",
    "private-key",
    "apikey",
    "api_key",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Create a deterministic full-content repository dump for "
            "scripts/bootstrap_graph.py."
        )
    )
    parser.add_argument(
        "repo_path",
        nargs="?",
        help="Path to the repository to dump.",
    )
    parser.add_argument(
        "output_path",
        nargs="?",
        help="Path for the generated content-dump text file.",
    )
    parser.add_argument(
        "--max-bytes",
        type=int,
        default=512_000,
        help=(
            "Maximum included file size in bytes. "
            "Default: 512000 (approximately 500 KB)."
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print included/skipped paths to stdout without writing a dump.",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run lightweight temporary-directory tests and exit.",
    )
    return parser.parse_args()


def get_git_commit(repo_path: Path) -> str:
    """Return current commit hash, or 'unavailable' if repo/git is unavailable."""
    try:
        result = subprocess.run(
            ["git", "-C", str(repo_path), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.strip()
    except (FileNotFoundError, subprocess.CalledProcessError):
        return "unavailable"


def normalize_relative_path(path: Path, repo_path: Path) -> str:
    """Return a repository-relative path using forward slashes."""
    return path.relative_to(repo_path).as_posix()


def is_excluded_directory(directory_name: str) -> bool:
    """Return whether a directory should be excluded from traversal."""
    return directory_name.lower() in EXCLUDED_DIR_NAMES


def is_sensitive_file(file_path: Path) -> bool:
    """Return whether a filename appears likely to contain sensitive data."""
    name = file_path.name.lower()

    if name in SENSITIVE_FILE_NAMES:
        return True

    if name.startswith(".env."):
        return True

    return any(fragment in name for fragment in SENSITIVE_NAME_FRAGMENTS)


def exclusion_reason(
    file_path: Path,
    repo_path: Path,
    output_path: Path | None,
    max_bytes: int,
) -> str | None:
    """
    Return a reason for excluding a file before attempting text decoding.
    Return None when the file should proceed to validation.
    """
    relative_parts = file_path.relative_to(repo_path).parts
    lowered_parts = {part.lower() for part in relative_parts[:-1]}

    if lowered_parts.intersection(EXCLUDED_DIR_NAMES):
        return "excluded directory"

    if output_path is not None and file_path.resolve() == output_path.resolve():
        return "output file"

    if is_sensitive_file(file_path):
        return "sensitive filename pattern"

    if file_path.suffix.lower() in EXCLUDED_EXTENSIONS:
        return f"excluded extension ({file_path.suffix.lower()})"

    try:
        file_size = file_path.stat().st_size
    except OSError as error:
        return f"unreadable metadata ({error.__class__.__name__})"

    if file_size > max_bytes:
        return f"exceeds max size ({file_size} bytes > {max_bytes} bytes)"

    return None


def read_plain_text(file_path: Path) -> tuple[str | None, str | None]:
    """
    Read UTF-8 text safely.

    Returns:
        (content, None) when included
        (None, reason) when skipped
    """
    try:
        raw = file_path.read_bytes()
    except OSError as error:
        return None, f"unreadable file ({error.__class__.__name__})"

    if b"\x00" in raw:
        return None, "binary content (NUL byte detected)"

    try:
        return raw.decode("utf-8"), None
    except UnicodeDecodeError:
        return None, "non-UTF-8 text or binary content"


def iter_candidate_files(repo_path: Path) -> Iterable[Path]:
    """
    Yield repository files in deterministic lexical order.

    os.walk directory pruning prevents descending into excluded directories.
    """
    for root, directories, filenames in os.walk(repo_path):
        directories[:] = sorted(
            directory
            for directory in directories
            if not is_excluded_directory(directory)
        )

        for filename in sorted(filenames):
            yield Path(root) / filename


def collect_files(
    repo_path: Path,
    output_path: Path | None,
    max_bytes: int,
) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """
    Collect included files and skipped files.

    Returns:
        included: [(relative_path, file_content), ...]
        skipped:  [(relative_path, reason), ...]
    """
    included: list[tuple[str, str]] = []
    skipped: list[tuple[str, str]] = []

    for file_path in iter_candidate_files(repo_path):
        relative_path = normalize_relative_path(file_path, repo_path)

        reason = exclusion_reason(
            file_path=file_path,
            repo_path=repo_path,
            output_path=output_path,
            max_bytes=max_bytes,
        )
        if reason is not None:
            skipped.append((relative_path, reason))
            continue

        content, read_reason = read_plain_text(file_path)
        if read_reason is not None:
            skipped.append((relative_path, read_reason))
            continue

        included.append((relative_path, content))

    return included, skipped


def format_dump(
    repo_path: Path,
    included: list[tuple[str, str]],
    skipped: list[tuple[str, str]],
    generated_at: str,
) -> str:
    """Format a complete content dump."""
    commit_hash = get_git_commit(repo_path)

    metadata = [
        f"Repository: {repo_path.name}",
        f"Repository path: {repo_path.resolve()}",
        f"Commit: {commit_hash}",
        f"Generated: {generated_at}",
        f"Included files: {len(included)}",
        f"Skipped files: {len(skipped)}",
        "Excluded directories: " + ", ".join(sorted(EXCLUDED_DIR_NAMES)),
        "Excluded extensions: " + ", ".join(sorted(EXCLUDED_EXTENSIONS)),
        "",
    ]

    parts = ["\n".join(metadata)]

    for relative_path, content in included:
        # Ensure each file body ends in exactly one newline before the next
        # delimiter, regardless of the source file's original trailing newline.
        normalized_content = content.rstrip("\n") + "\n"
        parts.append(
            f"{DELIMITER}\n"
            f"File: {relative_path}\n"
            f"{DELIMITER}\n"
            f"{normalized_content}"
        )

    return "\n".join(parts)


def write_dump(
    repo_path: Path,
    output_path: Path,
    max_bytes: int,
    generated_at: str | None = None,
) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """Create and write the dump. Returns included and skipped file records."""
    included, skipped = collect_files(
        repo_path=repo_path,
        output_path=output_path,
        max_bytes=max_bytes,
    )

    if generated_at is None:
        generated_at = datetime.now(timezone.utc).isoformat()

    dump_text = format_dump(
        repo_path=repo_path,
        included=included,
        skipped=skipped,
        generated_at=generated_at,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(dump_text, encoding="utf-8")

    return included, skipped


def print_report(
    included: list[tuple[str, str]],
    skipped: list[tuple[str, str]],
    dry_run: bool,
) -> None:
    """Print a concise deterministic report."""
    mode = "DRY RUN" if dry_run else "WRITE"
    print(f"[{mode}] Included files: {len(included)}")
    for relative_path, _ in included:
        print(f"  INCLUDE  {relative_path}")

    print(f"[{mode}] Skipped files: {len(skipped)}")
    for relative_path, reason in skipped:
        print(f"  SKIP     {relative_path} -- {reason}", file=sys.stderr)


def run_self_test() -> None:
    """Run lightweight tests using a temporary fixture repository."""
    with tempfile.TemporaryDirectory() as temporary_directory:
        repo_path = Path(temporary_directory) / "fixture_repo"
        repo_path.mkdir()

        (repo_path / "src").mkdir()
        (repo_path / "docs").mkdir()
        (repo_path / ".git").mkdir()
        (repo_path / "__pycache__").mkdir()

        (repo_path / "src" / "example.py").write_text(
            "def hello():\n    return 'world'\n",
            encoding="utf-8",
        )
        (repo_path / "docs" / "readme.md").write_text(
            "# Fixture\n\n## Example\n",
            encoding="utf-8",
        )
        (repo_path / ".env").write_text(
            "SECRET_VALUE=do-not-include\n",
            encoding="utf-8",
        )
        (repo_path / "image.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (repo_path / "__pycache__" / "cached.pyc").write_bytes(b"\x00\x01")
        (repo_path / ".git" / "config").write_text(
            "[core]\nrepositoryformatversion = 0\n",
            encoding="utf-8",
        )

        output_one = Path(temporary_directory) / "dump-one.txt"
        output_two = Path(temporary_directory) / "dump-two.txt"
        fixed_timestamp = "2026-12-04T00:00:00+00:00"

        included_one, skipped_one = write_dump(
            repo_path=repo_path,
            output_path=output_one,
            max_bytes=10_000,
            generated_at=fixed_timestamp,
        )
        included_two, skipped_two = write_dump(
            repo_path=repo_path,
            output_path=output_two,
            max_bytes=10_000,
            generated_at=fixed_timestamp,
        )

        dump_one = output_one.read_text(encoding="utf-8")
        dump_two = output_two.read_text(encoding="utf-8")

        # 1. Deterministic output with fixed metadata timestamp.
        assert dump_one == dump_two, "Dump output was not deterministic."

        # 2. Python and Markdown entries use expected markers.
        assert f"File: src/example.py" in dump_one
        assert f"File: docs/readme.md" in dump_one
        assert dump_one.count(DELIMITER) >= 4

        # 3. Sensitive/binary/excluded-directory content is excluded.
        included_paths = {path for path, _ in included_one}
        skipped_paths = {path for path, _ in skipped_one}

        assert "src/example.py" in included_paths
        assert "docs/readme.md" in included_paths
        assert ".env" in skipped_paths
        assert "image.png" in skipped_paths
        assert "__pycache__/cached.pyc" not in included_paths
        assert ".git/config" not in included_paths

        assert included_one == included_two
        assert skipped_one == skipped_two

    print("Self-test passed: deterministic traversal, delimiters, and exclusions verified.")


def main() -> int:
    args = parse_args()

    if args.self_test:
        run_self_test()
        return 0

    if not args.repo_path or not args.output_path:
        print(
            "Error: <repo-path> and <output-path> are required unless --self-test is used.",
            file=sys.stderr,
        )
        return 2

    if args.max_bytes <= 0:
        print("Error: --max-bytes must be greater than zero.", file=sys.stderr)
        return 2

    repo_path = Path(args.repo_path).expanduser().resolve()
    output_path = Path(args.output_path).expanduser().resolve()

    if not repo_path.exists():
        print(f"Error: repository path does not exist: {repo_path}", file=sys.stderr)
        return 2

    if not repo_path.is_dir():
        print(f"Error: repository path is not a directory: {repo_path}", file=sys.stderr)
        return 2

    included, skipped = collect_files(
        repo_path=repo_path,
        output_path=output_path,
        max_bytes=args.max_bytes,
    )

    if args.dry_run:
        print_report(included, skipped, dry_run=True)
        return 0

    generated_at = datetime.now(timezone.utc).isoformat()
    dump_text = format_dump(
        repo_path=repo_path,
        included=included,
        skipped=skipped,
        generated_at=generated_at,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(dump_text, encoding="utf-8")

    print_report(included, skipped, dry_run=False)
    print(f"Wrote content dump: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
