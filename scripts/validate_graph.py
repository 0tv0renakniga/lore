#!/usr/bin/env python3
"""Validate the lore graph.

Checks:
  - duplicate node IDs (across immutable and generated layers)
  - missing required fields: id, layer, kind, domain
  - unknown layers
  - dangling inline edges and dangling graph/edges.yaml endpoints
  - dangling generated ``implements`` edges; ``includes`` endpoints are files
  - domain/layer consistency (harness vs target)
  - generated layers may only contain code/doc nodes

Optional ``--check-sources`` confirms every target node's file exists and its
symbol still appears at or near the recorded line (default +/-5 lines). This
is opt-in so unit tests stay hermetic.

Usage:
    python scripts/validate_graph.py
    python scripts/validate_graph.py --check-sources
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

IMMUTABLE_LAYERS = {"conventions/core", "conventions/domain", "skill"}
GENERATED_LAYERS = {"code", "doc"}
VALID_LAYERS = IMMUTABLE_LAYERS | GENERATED_LAYERS
DEFAULT_SCOPE = "graph/pilot_scope.yaml"
DEFAULT_GENERATED_EDGES = "graph/edges.generated.yaml"
DEFAULT_SOURCE_WINDOW = 5
REQUIRED_FIELDS = {"id", "layer", "kind", "domain"}
DOMAIN_BY_LAYER = {
    "conventions/core": "harness",
    "conventions/domain": "harness",
    "skill": "harness",
    "code": "target",
    "doc": "target",
}


def load_nodes(path: str | Path) -> list[dict]:
    candidate = Path(path)
    if not candidate.is_file():
        return []
    with open(candidate, "r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or []
    return data if isinstance(data, list) else []


def load_edges(path: str | Path) -> list[dict]:
    candidate = Path(path)
    if not candidate.is_file():
        return []
    with open(candidate, "r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    edges = data.get("edges", []) if isinstance(data, dict) else []
    return edges if isinstance(edges, list) else []


def _node_symbol(node: dict) -> str:
    """Return the bare symbol name from a node ID (include/macro aware)."""
    name = str(node.get("id", "")).split("::")[-1]
    if name.startswith("include:"):
        return name.split(":", 1)[1]
    if name.startswith("macro:"):
        return name.split(":", 1)[1]
    return name


def validate_graph(
    nodes_path: str | Path = "graph/nodes.yaml",
    generated_path: str | Path = "",
    edges_path: str | Path = "graph/edges.yaml",
    generated_edges_path: str | Path = "",
) -> list[str]:
    """Return a list of validation error strings (empty means valid)."""
    errors: list[str] = []
    immutable = load_nodes(nodes_path)
    generated = load_nodes(generated_path)
    all_nodes = immutable + generated
    generated_indexes = set(range(len(immutable), len(all_nodes)))

    # 1. Duplicate IDs.
    seen: dict[str, int] = {}
    for index, node in enumerate(all_nodes):
        node_id = node.get("id", "")
        if not node_id:
            continue
        if node_id in seen:
            errors.append(
                f"duplicate node id {node_id!r} at index {index} (first at index {seen[node_id]})"
            )
        else:
            seen[node_id] = index
    id_set = set(seen)

    # 2. Required fields, unknown layers, generated-layer restrictions.
    for index, node in enumerate(all_nodes):
        node_id = node.get("id", f"<index {index}>")
        missing = REQUIRED_FIELDS - set(node)
        if missing:
            errors.append(f"node {node_id} missing required field(s): {', '.join(sorted(missing))}")
        layer = node.get("layer")
        if layer and layer not in VALID_LAYERS:
            errors.append(f"node {node_id} has unknown layer {layer!r}")
        if index in generated_indexes and layer in IMMUTABLE_LAYERS:
            errors.append(f"generated node {node_id} uses immutable layer {layer!r}")

    # 3. Domain consistency.
    for node in all_nodes:
        node_id = node.get("id", "?")
        layer = node.get("layer")
        expected = DOMAIN_BY_LAYER.get(layer)
        if expected and node.get("domain") != expected:
            errors.append(
                f"node {node_id} (layer {layer}) has domain={node.get('domain')!r}, "
                f"expected {expected!r}"
            )

    # 4. Dangling inline edges.
    for node in all_nodes:
        for edge in node.get("edges", []) or []:
            target = edge.get("target")
            if target and target not in id_set:
                errors.append(f"dangling inline edge {node.get('id')} -> {target}")

    # 5. Agent-authored edges: both endpoints must be node IDs.
    for edge in load_edges(edges_path):
        source = edge.get("from")
        target = edge.get("to")
        if source and source not in id_set:
            errors.append(f"dangling edge source {source!r} in {edges_path}")
        if target and target not in id_set:
            errors.append(f"dangling edge target {target!r} in {edges_path}")

    # 6. Generated edges. ``implements`` joins node IDs; ``includes`` joins
    #    target file paths, so it is checked against known files instead.
    known_files = {str(node.get("file")) for node in all_nodes if node.get("file")}
    for edge in load_edges(generated_edges_path):
        relation = edge.get("relation")
        source = edge.get("from")
        target = edge.get("to")
        if relation == "includes":
            if source and source not in known_files:
                errors.append(
                    f"generated includes edge source {source!r} is not a known target file"
                )
            if target and target not in known_files and edge.get("resolved") is not False:
                errors.append(
                    f"generated includes edge target {target!r} is not a known target file"
                )
            continue
        if source and source not in id_set:
            errors.append(f"dangling generated edge source {source!r} in {generated_edges_path}")
        if target and target not in id_set:
            errors.append(f"dangling generated edge target {target!r} in {generated_edges_path}")

    return errors


def load_scope(path: str | Path = DEFAULT_SCOPE) -> dict:
    candidate = Path(path)
    if not candidate.is_file():
        return {}
    with open(candidate, "r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    return data if isinstance(data, dict) else {}


def check_sources(
    nodes: list[dict],
    target_root: str | Path,
    window: int = DEFAULT_SOURCE_WINDOW,
) -> list[str]:
    """Return stale-source errors for target nodes.

    A node is stale when its file is missing, or when its symbol no longer
    appears within ``window`` lines of the recorded line.
    """
    root = Path(target_root)
    errors: list[str] = []
    for node in nodes:
        if node.get("domain") != "target":
            continue
        node_id = node.get("id", "?")
        file_rel = str(node.get("file", ""))
        if not file_rel:
            errors.append(f"stale node {node_id}: missing file field")
            continue
        path = root / file_rel
        if not path.is_file():
            errors.append(f"stale node {node_id}: missing file {file_rel}")
            continue
        symbol = _node_symbol(node)
        line = int(node.get("line", 0) or 0)
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        if line > 0:
            start = max(1, line - window)
            end = min(len(lines), line + window)
            haystack = "\n".join(lines[start - 1 : end])
            where = f"{file_rel}:{line}"
        else:
            haystack = "\n".join(lines)
            where = file_rel
        if symbol and symbol not in haystack:
            errors.append(
                f"stale node {node_id}: symbol {symbol!r} not found near {where}"
            )
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate lore graph files")
    parser.add_argument("--nodes", default="graph/nodes.yaml")
    parser.add_argument("--generated", default="", help="Optional extra generated-layer file")
    parser.add_argument("--edges", default="graph/edges.yaml")
    parser.add_argument("--generated-edges", default=DEFAULT_GENERATED_EDGES)
    parser.add_argument(
        "--check-sources",
        action="store_true",
        help="Verify target node files and symbols still exist (opt-in)",
    )
    parser.add_argument("--target-root", default=None, help="Override target repo root")
    parser.add_argument("--scope", default=DEFAULT_SCOPE, help="Scope file with target_repo")
    parser.add_argument(
        "--source-window",
        type=int,
        default=DEFAULT_SOURCE_WINDOW,
        help="Lines around the recorded line to search for the symbol",
    )
    args = parser.parse_args(argv)

    errors = validate_graph(
        args.nodes, args.generated, args.edges, args.generated_edges
    )
    if errors:
        print(f"Validation FAILED: {len(errors)} error(s)")
        for error in errors:
            print(f"  - {error}")
        return 1

    total = len(load_nodes(args.nodes)) + len(load_nodes(args.generated))
    print(f"Validation PASSED: {total} nodes, no errors")

    if args.check_sources:
        target_root = args.target_root or load_scope(args.scope).get("target_repo")
        if not target_root:
            print(
                "Sources FAILED: no target_repo in scope and no --target-root",
                file=sys.stderr,
            )
            return 1
        nodes = load_nodes(args.nodes) + load_nodes(args.generated)
        source_errors = check_sources(nodes, target_root, args.source_window)
        if source_errors:
            print(f"Sources FAILED: {len(source_errors)} stale node(s)")
            for error in source_errors:
                print(f"  - {error}")
            return 1
        target_count = sum(1 for node in nodes if node.get("domain") == "target")
        print(f"Sources PASSED: {target_count} target node(s) verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
