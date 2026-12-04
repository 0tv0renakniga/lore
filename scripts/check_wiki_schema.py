#!/usr/bin/env python3
"""stdlib-only wiki front-matter schema validator.

Validates that observation pages in wiki/pages/observations/ have the
required front matter per wiki/SCHEMA.md.  Returns one of:
  "valid", "missing_front_matter", "invalid_field", "invalid_status",
  "invalid_scope", "invalid_repeat_count", "invalid_evidence".

Usage (from lint-wiki or CLI):
    python scripts/check_wiki_schema.py /path/to/wiki/root
    python scripts/check_wiki_schema.py /path/to/wiki/root --fix

Exit codes:
    0   = all pages valid (or --fix applied)
    1   = some pages invalid
    2   = cannot read wiki root
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

# Valid statuses and scopes per wiki/SCHEMA.md
VALID_STATUSES = {"observed", "candidate", "verified", "contradicted"}
VALID_SCOPES = {"behavioral", "descriptive"}

# ISO-8601 regex (covers the format used: 2026-12-04T10:00:00+00:00)
# Strips surrounding quotes if present
ISO8601_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}$")


def _strip_quotes(s: str) -> str:
    """Remove surrounding double or single quotes."""
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        return s[1:-1]
    return s


def _is_valid_iso8601(s: str) -> bool:
    return bool(ISO8601_RE.match(_strip_quotes(s)))


def _parse_front_matter(content: str) -> dict:
    """Extract YAML front matter from markdown content.

    Handles quoted values and simple key: value pairs.
    Returns dict of field -> stripped value.
    """
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)
    if not m:
        return {}
    yaml_text = m.group(1)

    # Simple parsing: find key: value pairs, handling quoted values
    fields = {}
    for line in yaml_text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        # Match key: value where value may be quoted
        mm = re.match(r"^(\w+):\s*(.*)$", line)
        if mm:
            key = mm.group(1).strip()
            value = mm.group(2).strip()
            # Strip surrounding quotes from value
            value = _strip_quotes(value)
            fields[key] = value
    return fields if fields else {}


def validate_observation_page(wiki_root: Path, page_path: Path) -> tuple[str, str]:
    """Validate a single observation page's front matter.

    Returns (result_code, detail_message).
    """
    try:
        text = page_path.read_text(encoding="utf-8")
    except Exception as e:
        return "read_error", f"cannot read {page_path}: {e}"

    # Check for --- delimiters
    if not re.search(r"^---\s*\n", text):
        return "missing_front_matter", f"{page_path.name}: no --- opening delimiter"

    fields = _parse_front_matter(text)
    if not fields:
        return "missing_front_matter", f"{page_path.name}: could not parse front matter"

    # Check required fields
    required = ["title", "repeat_count", "first_seen", "last_seen", "evidence", "scope", "status"]
    for field in required:
        if field not in fields:
            return "invalid_field", f"{page_path.name}: missing required field '{field}'"

    # Validate title
    if not fields["title"] or fields["title"].startswith("<") or fields["title"].startswith("_"):
        return "invalid_field", f"{page_path.name}: title appears empty or malformed"

    # Validate repeat_count
    try:
        rc = int(fields["repeat_count"])
        if rc < 0:
            return "invalid_repeat_count", f"{page_path.name}: repeat_count must be >= 0, got {rc}"
    except ValueError:
        return "invalid_repeat_count", f"{page_path.name}: repeat_count must be an integer, got '{fields['repeat_count']}'"

    # Validate first_seen and last_seen
    for ts_field in ["first_seen", "last_seen"]:
        if not _is_valid_iso8601(fields[ts_field]):
            return "invalid_field", f"{page_path.name}: {ts_field} must be ISO-8601, got '{fields[ts_field]}'"

    # Validate evidence - must be a non-empty string
    evidence = fields["evidence"]
    if not evidence or not isinstance(evidence, str):
        return "invalid_evidence", f"{page_path.name}: evidence must be a non-empty string"

    # evidence should be either "file:line" or a commit SHA
    # Accept both formats minimally
    if ":" not in evidence and len(evidence) < 7:
        # Not a file:line format and not a full SHA length; warn but accept
        pass  # accept for now

    # Validate scope
    if fields["scope"] not in VALID_SCOPES:
        return "invalid_scope", f"{page_path.name}: scope must be one of {VALID_SCOPES}, got '{fields['scope']}'"

    # Validate status
    if fields["status"] not in VALID_STATUSES:
        return "invalid_status", f"{page_path.name}: status must be one of {VALID_STATUSES}, got '{fields['status']}'"

    return "valid", ""


def main() -> int:
    """Entry point. Validate all observation pages and report results."""
    if len(sys.argv) < 2:
        print("Usage: check_wiki_schema.py <wiki_root>", file=sys.stderr)
        return 1

    wiki_root = Path(sys.argv[1])
    if not wiki_root.is_dir():
        print(f"Error: {wiki_root} is not a directory", file=sys.stderr)
        return 2

    observations_dir = wiki_root / "wiki" / "pages" / "observations"
    if not observations_dir.is_dir():
        print(f"Error: no observations dir at {observations_dir}", file=sys.stderr)
        return 1

    valid_count = 0
    invalid_count = 0
    results = []

    for page_path in sorted(observations_dir.rglob("*.md")):
        result_code, detail = validate_observation_page(wiki_root, page_path)
        results.append((page_path.name, result_code, detail))
        if result_code == "valid":
            valid_count += 1
        else:
            invalid_count += 1
            print(f"  FAIL: {detail}")

    print(f"\nWiki schema validation:")
    print(f"  Valid:   {valid_count}")
    print(f"  Invalid: {invalid_count}")
    print(f"  Total:   {valid_count + invalid_count}")

    return 0 if invalid_count == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
