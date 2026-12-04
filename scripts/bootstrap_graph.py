#!/usr/bin/env python3
"""
bootstrap_graph.py
-------------------
Deterministic, regex-based partitioner that converts a repo digest (from
gitingest, qad_gitingest.py, or any concatenated dump using "File: <path>"
markers) into seed nodes for graph/nodes.yaml.

Usage:
    python bootstrap_graph.py digest.txt -o graph/nodes.yaml

No internet access or LLM calls required. Pure regex + heuristics, so the
same input always produces the same graph (reproducible seed).
"""
import re
import sys
import json
import argparse
from pathlib import Path

FILE_SPLIT_RE = re.compile(r"={10,}\nFile:\s*(.+?)\n={10,}\n", re.MULTILINE)
C_NON_DECLARATION_PREFIX_WORDS = {"else", "do", "return", "case", "goto", "break", "continue"}
PY_DEF_RE     = re.compile(r"^(def|class)\s+(\w+)", re.MULTILINE)
MD_HEADER_RE  = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)

DOMAIN_KEYWORDS = {
    "payment": ["payment", "checkout", "billing", "stripe", "invoice"],
    "auth":    ["auth", "login", "token", "session", "oauth"],
    "ui":      ["component", "view", "template", "render", "style"],
    "data":    ["model", "schema", "migration", "db", "repository"],
    "infra":   ["config", "deploy", "docker", "ci", "pipeline"],
}


def infer_triggers(path: str):
    stem = path.lower()
    triggers = [Path(path).name]
    for domain, kws in DOMAIN_KEYWORDS.items():
        if any(kw in stem for kw in kws):
            triggers.append(domain)
    return sorted(set(triggers))


def infer_slope(path: str, depth_hint: int):
    # Shallower / core-sounding files are low-slope (easy reach);
    # deep, domain-specific, or "legacy/edge" files are uphill.
    stem = path.lower()
    if any(k in stem for k in ["core", "util", "common", "base"]):
        return "flat"
    if any(k in stem for k in ["legacy", "edge_case", "workaround", "deprecated"]):
        return "uphill"
    return "flat" if depth_hint <= 2 else "uphill"


def est_tokens(text: str) -> int:
    # Deterministic char/4 approximation, no tokenizer dependency needed.
    return max(1, len(text) // 4)


def partition(text: str):
    parts = FILE_SPLIT_RE.split(text)[1:]
    files = list(zip(parts[0::2], parts[1::2]))
    nodes = []
    for path, content in files:
        path = path.strip()
        depth = path.count("/")
        if path.endswith(".py"):
            for m in PY_DEF_RE.finditer(content):
                kind, name = m.groups()
                # Skip matches whose name is a non-declaration prefix word
                # (exact match or starts with the word + underscore, to handle names like "return_")
                _non_decl = C_NON_DECLARATION_PREFIX_WORDS | {w + "_" for w in C_NON_DECLARATION_PREFIX_WORDS}
                if name in _non_decl:
                    continue
                start = m.start()
                snippet = content[start:start + 400]
                nodes.append({
                    "id": f"{path}::{name}",
                    "layer": "code",
                    "kind": kind,
                    "file": path,
                    "token_cost": est_tokens(snippet),
                    "summary": snippet.splitlines()[0][:100],
                    "triggers": infer_triggers(path),
                    "slope_from_root": infer_slope(path, depth),
                    "verified": False,
                    "edges": [],
                })
        elif path.endswith(".md"):
            for m in MD_HEADER_RE.finditer(content):
                level, title = m.groups()
                nodes.append({
                    "id": f"{path}::{title.strip()}",
                    "layer": "doc",
                    "kind": f"h{len(level)}",
                    "file": path,
                    "token_cost": est_tokens(title) + 10,
                    "summary": title.strip()[:100],
                    "triggers": infer_triggers(path),
                    "slope_from_root": infer_slope(path, depth),
                    "verified": False,
                    "edges": [],
                })
    return nodes


def to_yaml(nodes):
    # Minimal hand-rolled YAML emitter so the script has zero dependencies
    # (avoids relying on pyyaml being installed in every agent sandbox).
    lines = []
    for n in nodes:
        lines.append(f"- id: {json.dumps(n['id'])}")
        lines.append(f"  layer: {json.dumps(n['layer'])}")
        lines.append(f"  kind: {n['kind']}")
        lines.append(f"  file: {json.dumps(n['file'])}")
        lines.append(f"  token_cost: {n['token_cost']}")
        lines.append(f"  summary: {json.dumps(n['summary'])}")
        lines.append(f"  triggers: {json.dumps(n['triggers'])}")
        lines.append(f"  slope_from_root: {n['slope_from_root']}")
        lines.append(f"  verified: {str(n['verified']).lower()}")
        lines.append(f"  edges: []")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("digest", help="Path to gitingest-style digest text file")
    ap.add_argument("-o", "--out", default="-", help="Output path (default: stdout)")
    args = ap.parse_args()

    text = Path(args.digest).read_text(encoding="utf-8", errors="ignore")
    nodes = partition(text)
    out_text = to_yaml(nodes)

    if args.out == "-":
        sys.stdout.write(out_text)
    else:
        Path(args.out).write_text(out_text, encoding="utf-8")
        print(f"Wrote {len(nodes)} nodes to {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
