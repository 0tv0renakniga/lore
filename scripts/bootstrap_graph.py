#!/usr/bin/env python3
"""Deterministic seed-graph parser for content dumps.

Consumes a gitingest-style dump with ``File: <path>`` markers and emits one
node per structural symbol. Supported inputs:

  - C / C++ (``.c``, ``.h``, ``.cc``, ``.cpp``, ``.hpp``): includes,
    function definitions, function declarations, struct/union/enum,
    typedef struct/union, and ``#define`` macros
  - Python (``.py``): def, class
  - Fortran (``.f``, ``.for``, ``.f90``, ``.f95``): subroutine, function,
    program
  - Markdown (``.md``): headings

Usage:
    python scripts/bootstrap_graph.py <content-dump> -o <nodes.yaml>
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

FILE_SPLIT_RE = re.compile(r"={10,}\nFile:\s*(.+?)\n={10,}\n", re.MULTILINE)
PY_DEF_RE = re.compile(r"^\s*(def|class)\s+(\w+)", re.MULTILINE)
MD_HEADER_RE = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)
FORTRAN_DECL_RE = re.compile(
    r"^\s*(?:(?:DOUBLE\s+PRECISION|INTEGER|REAL|LOGICAL|CHARACTER(?:\*\d+)?)\s+)?"
    r"(SUBROUTINE|FUNCTION|PROGRAM)\s+(\w+)",
    re.IGNORECASE,
)
C_INCLUDE_RE = re.compile(r'^\s*#\s*include\s+([<"])([^>"]+)[>"]')
C_MACRO_RE = re.compile(r"^\s*#\s*define\s+(\w+)")
C_TYPEDEF_RE = re.compile(r"^\s*typedef\s+(struct|union)\s+(\w*)")
C_AGGREGATE_RE = re.compile(r"^\s*(struct|union|enum)\s+(\w+)")
C_KEYWORDS = {
    "if", "else", "for", "while", "switch", "case", "do", "return", "goto",
    "break", "continue", "sizeof", "typedef", "struct", "union", "enum",
    "static", "const", "volatile", "extern", "inline", "register", "auto",
}

DOMAIN_KEYWORDS = {
    "payment": ["payment", "checkout", "billing", "stripe", "invoice"],
    "auth": ["auth", "login", "token", "session", "oauth"],
    "ui": ["component", "view", "template", "render", "style"],
    "data": ["model", "schema", "migration", "db", "repository"],
    "infra": ["config", "deploy", "docker", "ci", "pipeline"],
}


def infer_triggers(path: str) -> list[str]:
    stem = path.lower()
    triggers = [Path(path).name]
    for domain, keywords in DOMAIN_KEYWORDS.items():
        if any(keyword in stem for keyword in keywords):
            triggers.append(domain)
    return sorted(set(triggers))


def infer_slope(path: str, depth_hint: int) -> str:
    stem = path.lower()
    if any(key in stem for key in ["core", "util", "common", "base"]):
        return "flat"
    if any(key in stem for key in ["legacy", "edge_case", "workaround", "deprecated"]):
        return "uphill"
    return "flat" if depth_hint <= 2 else "uphill"


def est_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _node(
    path: str, name: str, kind: str, layer: str, snippet: str, depth: int, line: int = 0
) -> dict:
    return {
        "id": f"{path}::{name}",
        "layer": layer,
        "kind": kind,
        "file": path,
        "line": line,
        "domain": "target",
        "token_cost": est_tokens(snippet),
        "summary": snippet.splitlines()[0].strip()[:100],
        "triggers": infer_triggers(path),
        "slope_from_root": infer_slope(path, depth),
        "verified": False,
        "edges": [],
    }


def _add(nodes_by_id: dict[str, dict], node: dict) -> None:
    """Add a node, preferring definitions over forward declarations."""
    existing = nodes_by_id.get(node["id"])
    if existing is None:
        nodes_by_id[node["id"]] = node
        return
    if existing["kind"] == "function-declaration" and node["kind"] == "function":
        nodes_by_id[node["id"]] = node


def _clean_c_line(line: str, in_block_comment: bool) -> tuple[str, bool]:
    """Strip C/C++ comments and literal contents in one left-to-right pass.

    Handles ``//`` line comments (including banners such as ``//****``) and
    ``/* ... */`` block comments without mistaking the star in ``//*`` for a
    block-comment opener.
    """
    result: list[str] = []
    index = 0
    quote: str | None = None
    while index < len(line):
        char = line[index]
        following = line[index + 1] if index + 1 < len(line) else ""

        if in_block_comment:
            if char == "*" and following == "/":
                in_block_comment = False
                index += 2
                continue
            result.append(" ")
            index += 1
            continue

        if quote:
            if char == "\\":
                result.append(" ")
                index += 2
                continue
            if char == quote:
                quote = None
            result.append(" ")
            index += 1
            continue

        if char in ("'", '"'):
            quote = char
            result.append(" ")
            index += 1
            continue
        if char == "/" and following == "/":
            break
        if char == "/" and following == "*":
            in_block_comment = True
            index += 2
            continue
        result.append(char)
        index += 1
    return "".join(result), in_block_comment


def _match_c_function(cleaned: str) -> tuple[str, str] | None:
    """Return (name, 'function'|'function-declaration') for a top-level line."""
    text = cleaned.strip()
    if not text or text.startswith("#"):
        return None

    if text.endswith(";"):
        kind = "function-declaration"
        signature = text[:-1].strip()
    elif "{" in text:
        # Handles both "int main(){" and one-line "int f(){ return 0; }".
        kind = "function"
        signature = text.split("{", 1)[0].strip()
    elif text.endswith(")"):
        # A definition whose opening brace is on the next line.
        kind = "function"
        signature = text
    else:
        return None

    if not signature.endswith(")"):
        return None
    if "=" in signature.split("(", 1)[0]:
        return None

    # Split return type / name / args at the first '('.
    prefix = signature.split("(", 1)[0].strip()
    if not prefix:
        return None
    # Support "double *foo" and "int main".
    match = re.search(r"([A-Za-z_]\w*)\s*$", prefix)
    if not match:
        return None
    name = match.group(1)
    if name.lower() in C_KEYWORDS:
        return None
    return_type = prefix[: match.start()].strip()
    if any(word in C_KEYWORDS for word in re.findall(r"[A-Za-z_]\w*", return_type)):
        return None
    return name, kind


def parse_c(path: str, content: str) -> list[dict]:
    nodes_by_id: dict[str, dict] = {}
    depth = 0
    in_block_comment = False
    lines = content.splitlines()

    for line_number, raw_line in enumerate(lines):
        cleaned, in_block_comment = _clean_c_line(raw_line, in_block_comment)
        stripped = cleaned.strip()

        if depth == 0 and stripped:
            include = C_INCLUDE_RE.match(raw_line)
            if include:
                opener, header = include.groups()
                if opener == '"':
                    _add(
                        nodes_by_id,
                        _node(
                            path,
                            f"include:{header}",
                            "include",
                            "code",
                            raw_line,
                            path.count("/"),
                            line_number + 1,
                        ),
                    )
            else:
                macro = C_MACRO_RE.match(cleaned)
                typedef = C_TYPEDEF_RE.match(cleaned)
                aggregate = C_AGGREGATE_RE.match(cleaned)
                if macro:
                    name = macro.group(1)
                    _add(
                        nodes_by_id,
                        _node(
                            path,
                            f"macro:{name}",
                            "macro",
                            "code",
                            raw_line,
                            path.count("/"),
                            line_number + 1,
                        ),
                    )
                elif typedef:
                    aggregate_kind, name = typedef.groups()
                    if name:
                        _add(
                            nodes_by_id,
                            _node(
                                path,
                                name,
                                f"typedef-{aggregate_kind}",
                                "code",
                                raw_line,
                                path.count("/"),
                                line_number + 1,
                            ),
                        )
                elif aggregate and "(" not in stripped:
                    aggregate_kind, name = aggregate.groups()
                    _add(
                        nodes_by_id,
                        _node(
                            path,
                            name,
                            aggregate_kind,
                            "code",
                            raw_line,
                            path.count("/"),
                            line_number + 1,
                        ),
                    )
                else:
                    function = _match_c_function(cleaned)
                    if function:
                        name, kind = function
                        # A definition with '{' on the next non-empty line.
                        if kind == "function" and stripped.endswith(")"):
                            for lookahead in lines[line_number + 1 :]:
                                if lookahead.strip():
                                    if lookahead.strip().startswith("{"):
                                        break
                                    kind = "function-declaration"
                                    break
                        _add(
                            nodes_by_id,
                            _node(
                                path,
                                name,
                                kind,
                                "code",
                                raw_line,
                                path.count("/"),
                                line_number + 1,
                            ),
                        )

        depth += cleaned.count("{") - cleaned.count("}")
        depth = max(depth, 0)

    return list(nodes_by_id.values())


def parse_python(path: str, content: str) -> list[dict]:
    nodes_by_id: dict[str, dict] = {}
    for match in PY_DEF_RE.finditer(content):
        kind, name = match.groups()
        snippet = content[match.start() : match.start() + 400]
        line = content.count("\n", 0, match.start()) + 1
        _add(
            nodes_by_id,
            _node(path, name, kind, "code", snippet, path.count("/"), line),
        )
    return list(nodes_by_id.values())


def parse_fortran(path: str, content: str) -> list[dict]:
    nodes_by_id: dict[str, dict] = {}
    for line_number, line in enumerate(content.splitlines(), start=1):
        if line[:1] in {"c", "C", "*"}:
            continue
        match = FORTRAN_DECL_RE.match(line)
        if not match:
            continue
        kind, name = match.groups()
        _add(
            nodes_by_id,
            _node(path, name, kind.lower(), "code", line, path.count("/"), line_number),
        )
    return list(nodes_by_id.values())


def parse_markdown(path: str, content: str) -> list[dict]:
    nodes_by_id: dict[str, dict] = {}
    for match in MD_HEADER_RE.finditer(content):
        level, title = match.groups()
        title = title.strip()
        line = content.count("\n", 0, match.start()) + 1
        _add(
            nodes_by_id,
            _node(path, title, f"h{len(level)}", "doc", title, path.count("/"), line),
        )
    return list(nodes_by_id.values())


C_SUFFIXES = {".c", ".h", ".cc", ".cpp", ".cxx", ".hpp", ".hh"}
FORTRAN_SUFFIXES = {".f", ".for", ".f77", ".f90", ".f95", ".f03", ".f08"}


def partition(text: str) -> list[dict]:
    """Parse a content dump into deterministic graph nodes."""
    parts = FILE_SPLIT_RE.split(text)[1:]
    files = list(zip(parts[0::2], parts[1::2]))
    nodes_by_id: dict[str, dict] = {}

    for raw_path, content in files:
        path = raw_path.strip()
        suffix = Path(path).suffix.lower()
        if suffix in C_SUFFIXES:
            parsed = parse_c(path, content)
        elif suffix == ".py":
            parsed = parse_python(path, content)
        elif suffix in FORTRAN_SUFFIXES:
            parsed = parse_fortran(path, content)
        elif suffix == ".md":
            parsed = parse_markdown(path, content)
        else:
            continue
        for node in parsed:
            _add(nodes_by_id, node)

    return list(nodes_by_id.values())


def to_yaml(nodes: list[dict]) -> str:
    """Deterministic YAML emitter (no PyYAML dependency)."""
    lines: list[str] = []
    for node in nodes:
        lines.append(f"- id: {json.dumps(node['id'])}")
        lines.append(f"  layer: {json.dumps(node['layer'])}")
        lines.append(f"  kind: {json.dumps(node['kind'])}")
        lines.append(f"  file: {json.dumps(node['file'])}")
        lines.append(f"  line: {node.get('line', 0)}")
        lines.append(f"  domain: {json.dumps(node['domain'])}")
        lines.append(f"  token_cost: {node['token_cost']}")
        lines.append(f"  summary: {json.dumps(node['summary'])}")
        lines.append(f"  triggers: {json.dumps(node['triggers'])}")
        lines.append(f"  slope_from_root: {json.dumps(node['slope_from_root'])}")
        lines.append(f"  verified: {str(node['verified']).lower()}")
        lines.append("  edges: []")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bootstrap a deterministic seed graph")
    parser.add_argument("digest", help="Path to gitingest-style content dump")
    parser.add_argument("-o", "--out", default="-", help="Output path (default: stdout)")
    args = parser.parse_args(argv)

    text = Path(args.digest).read_text(encoding="utf-8", errors="ignore")
    nodes = partition(text)
    output = to_yaml(nodes)
    if args.out == "-":
        sys.stdout.write(output)
    else:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(output, encoding="utf-8")
        print(f"Wrote {len(nodes)} nodes to {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
