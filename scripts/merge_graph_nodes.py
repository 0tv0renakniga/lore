#!/usr/bin/env python3
"""Safely merge generated graph nodes into the canonical graph.

Immutable layers (preserved exactly, never modified):
  - conventions/core
  - conventions/domain
  - skill
  - graph/edges.yaml (agent-authored cross-node relationships)

Generated layers (replaced on every merge):
  - code
  - doc

``graph/nodes.yaml`` is the canonical merged graph: immutable nodes followed by
the current generated nodes. The merge reads a freshly bootstrapped staging
file (``--source``), drops the previous generated nodes, appends the new ones,
and writes the canonical file deterministically. Re-running with the same
source is byte-identical.

Usage:
    python scripts/merge_graph_nodes.py --source /tmp/opencode/AE8_nodes.yaml
    python scripts/merge_graph_nodes.py --source ... --dry-run
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import yaml

IMMUTABLE_LAYERS = {"conventions/core", "conventions/domain", "skill"}
GENERATED_LAYERS = {"code", "doc"}
DOMAIN_BY_LAYER = {
    "conventions/core": "harness",
    "conventions/domain": "harness",
    "skill": "harness",
    "code": "target",
    "doc": "target",
}

DEFAULT_NODES = Path("graph/nodes.yaml")
DEFAULT_EDGES = Path("graph/edges.yaml")


def load_nodes(path: str | Path) -> list[dict]:
    candidate = Path(path)
    if not candidate.is_file():
        return []
    with open(candidate, "r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or []
    if not isinstance(data, list):
        raise ValueError(f"{candidate} must contain a YAML list of nodes")
    return [node for node in data if isinstance(node, dict)]


def dump_nodes(nodes: list[dict]) -> str:
    """Deterministic YAML serialization."""
    return yaml.safe_dump(
        nodes,
        sort_keys=False,
        default_flow_style=False,
        allow_unicode=True,
    )


def normalize_generated(nodes: list[dict]) -> tuple[list[dict], list[str]]:
    """Validate generated nodes and force ``domain: target``."""
    normalized: list[dict] = []
    errors: list[str] = []
    seen: set[str] = set()
    for index, node in enumerate(nodes):
        node_id = node.get("id")
        layer = node.get("layer")
        if not node_id:
            errors.append(f"generated node at index {index} has no id")
            continue
        if layer in IMMUTABLE_LAYERS:
            errors.append(
                f"generated node {node_id} uses immutable layer {layer!r}; refusing to merge"
            )
            continue
        if layer not in GENERATED_LAYERS:
            errors.append(f"generated node {node_id} has unknown layer {layer!r}")
            continue
        if node_id in seen:
            continue
        seen.add(node_id)
        clean = dict(node)
        clean["domain"] = DOMAIN_BY_LAYER[layer]
        normalized.append(clean)
    return normalized, errors


def split_current(nodes: list[dict]) -> tuple[list[dict], list[dict], list[str]]:
    """Split the canonical graph into immutable and generated nodes."""
    immutable: list[dict] = []
    generated: list[dict] = []
    errors: list[str] = []
    for node in nodes:
        layer = node.get("layer")
        if layer in IMMUTABLE_LAYERS:
            immutable.append(node)
        elif layer in GENERATED_LAYERS:
            generated.append(node)
        else:
            errors.append(f"node {node.get('id')!r} has unknown layer {layer!r}")
    return immutable, generated, errors


def git_is_dirty(paths: list[Path], cwd: Path | None = None) -> bool | None:
    """Return True/False for a git work tree, or None when not a git repo."""
    try:
        result = subprocess.run(
            ["git", "status", "--porcelain", "--", *[str(path) for path in paths]],
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return None
    if result.returncode != 0:
        return None
    return bool(result.stdout.strip())


def merge_graph(
    nodes_path: str | Path = DEFAULT_NODES,
    source_path: str | Path | None = None,
    edges_path: str | Path = DEFAULT_EDGES,
    generated_snapshot: str | Path | None = None,
    dry_run: bool = False,
    allow_dirty: bool = False,
    cwd: str | Path | None = None,
) -> dict:
    """Merge a freshly generated node set into the canonical graph.

    Raises RuntimeError on a dirty tree when ``allow_dirty`` is false, and
    ValueError on layer violations.
    """
    nodes_path = Path(nodes_path)
    edges_path = Path(edges_path)

    dirty = git_is_dirty([nodes_path, edges_path], cwd=cwd)
    if dirty and not allow_dirty:
        raise RuntimeError(
            "refusing to merge: working tree is dirty for graph files "
            f"({nodes_path}, {edges_path}); commit/stash first or pass --allow-dirty"
        )

    current = load_nodes(nodes_path)
    immutable, old_generated, split_errors = split_current(current)
    if split_errors:
        raise ValueError("; ".join(split_errors))

    if source_path is None:
        new_generated, errors = normalize_generated(old_generated)
    else:
        new_generated, errors = normalize_generated(load_nodes(source_path))
    if errors:
        raise ValueError("; ".join(errors))

    immutable_ids = {node.get("id") for node in immutable}
    collisions = [node["id"] for node in new_generated if node["id"] in immutable_ids]
    if collisions:
        raise ValueError(
            "generated node IDs collide with immutable nodes: " + ", ".join(sorted(collisions))
        )

    old_ids = {node.get("id") for node in old_generated if node.get("id")}
    new_ids = {node["id"] for node in new_generated}
    added = new_ids - old_ids
    removed = old_ids - new_ids
    unchanged = new_ids & old_ids

    merged = immutable + new_generated
    summary = {
        "added": len(added),
        "removed": len(removed),
        "unchanged": len(unchanged),
        "immutable_count": len(immutable),
        "generated_count": len(new_generated),
        "total_count": len(merged),
        "added_ids": sorted(added)[:10],
        "removed_ids": sorted(removed)[:10],
    }

    if not dry_run:
        rendered = dump_nodes(merged)
        nodes_path.parent.mkdir(parents=True, exist_ok=True)
        if not nodes_path.is_file() or nodes_path.read_text(encoding="utf-8") != rendered:
            nodes_path.write_text(rendered, encoding="utf-8")
        if generated_snapshot is not None:
            snapshot_path = Path(generated_snapshot)
            snapshot_path.parent.mkdir(parents=True, exist_ok=True)
            snapshot_path.write_text(dump_nodes(new_generated), encoding="utf-8")

    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Merge generated graph nodes safely")
    parser.add_argument("--nodes", default=str(DEFAULT_NODES))
    parser.add_argument("--source", default=None, help="Freshly bootstrapped staging node file")
    parser.add_argument("--edges", default=str(DEFAULT_EDGES))
    parser.add_argument(
        "--generated-snapshot",
        default=None,
        help="Optional path to also write a generated-only snapshot",
    )
    parser.add_argument("--dry-run", action="store_true", help="Report counts without writing")
    parser.add_argument(
        "--allow-dirty",
        action="store_true",
        help="Proceed even when graph files have uncommitted changes",
    )
    parser.add_argument("--validate", action="store_true", help="Validate after merging")
    args = parser.parse_args(argv)

    try:
        summary = merge_graph(
            nodes_path=args.nodes,
            source_path=args.source,
            edges_path=args.edges,
            generated_snapshot=args.generated_snapshot,
            dry_run=args.dry_run,
            allow_dirty=args.allow_dirty,
        )
    except (RuntimeError, ValueError) as error:
        print(f"merge_graph: {error}", file=sys.stderr)
        return 2

    print("Merge summary:")
    print(f"  Added: {summary['added']}")
    print(f"  Removed: {summary['removed']}")
    print(f"  Unchanged: {summary['unchanged']}")
    print(f"  Immutable nodes: {summary['immutable_count']}")
    print(f"  Generated nodes: {summary['generated_count']}")
    print(f"  Total nodes: {summary['total_count']}")
    print(f"  Added IDs (first 10): {', '.join(summary['added_ids']) or '(none)'}")
    print(f"  Removed IDs (first 10): {', '.join(summary['removed_ids']) or '(none)'}")
    if args.dry_run:
        print("  Mode: dry-run (no files written)")

    if args.validate:
        from scripts.validate_graph import validate_graph

        errors = validate_graph(args.nodes, "", args.edges)
        if errors:
            print(f"\nValidation FAILED: {len(errors)} error(s)")
            for error in errors:
                print(f"  - {error}")
            return 1
        print("\nValidation PASSED: no errors found")
    return 0


if __name__ == "__main__":
    sys.exit(main())
