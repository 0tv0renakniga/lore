#!/usr/bin/env python3
"""Validate the lore graph.

Checks:
  - duplicate node IDs (across immutable and generated layers)
  - missing required fields: id, layer, kind, domain
  - unknown layers
  - dangling inline edges and dangling graph/edges.yaml endpoints
  - domain/layer consistency (harness vs target)
  - generated layers may only contain code/doc nodes

Usage:
    python scripts/validate_graph.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

IMMUTABLE_LAYERS = {"conventions/core", "conventions/domain", "skill"}
GENERATED_LAYERS = {"code", "doc"}
VALID_LAYERS = IMMUTABLE_LAYERS | GENERATED_LAYERS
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


def validate_graph(
    nodes_path: str | Path = "graph/nodes.yaml",
    generated_path: str | Path = "graph/nodes.generated.yaml",
    edges_path: str | Path = "graph/edges.yaml",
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

    # 5. Dangling agent-authored edges.
    for edge in load_edges(edges_path):
        source = edge.get("from")
        target = edge.get("to")
        if source and source not in id_set:
            errors.append(f"dangling edge source {source!r} in {edges_path}")
        if target and target not in id_set:
            errors.append(f"dangling edge target {target!r} in {edges_path}")

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate lore graph files")
    parser.add_argument("--nodes", default="graph/nodes.yaml")
    parser.add_argument("--generated", default="graph/nodes.generated.yaml")
    parser.add_argument("--edges", default="graph/edges.yaml")
    args = parser.parse_args(argv)

    errors = validate_graph(args.nodes, args.generated, args.edges)
    if errors:
        print(f"Validation FAILED: {len(errors)} error(s)")
        for error in errors:
            print(f"  - {error}")
        return 1

    total = len(load_nodes(args.nodes)) + len(load_nodes(args.generated))
    print(f"Validation PASSED: {total} nodes, no errors")
    return 0


if __name__ == "__main__":
    sys.exit(main())
