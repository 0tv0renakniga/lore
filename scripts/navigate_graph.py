#!/usr/bin/env python3
"""Select the minimum-cost set of graph nodes for a task intent.

Always loads ``conventions/core/`` nodes (and any node marked ``core: true``),
then walks the cheapest intent-relevant neighbours until the token budget is
exhausted. Prints the selected node IDs and total token cost.

Usage:
    python scripts/navigate_graph.py --intent "fix checkout validation" --domain target
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.cost_function import compute_node_cost, load_config  # noqa: E402

VALID_DOMAINS = ("harness", "target", "both")
TRAVERSABLE_RELATIONS = {"requires", "applies_to", "triggers"}


def load_nodes(*paths: str | Path) -> list[dict]:
    nodes: list[dict] = []
    for path in paths:
        candidate = Path(path)
        if not candidate.is_file():
            continue
        with open(candidate, "r", encoding="utf-8") as handle:
            data = yaml.safe_load(handle) or []
        if isinstance(data, list):
            nodes.extend(data)
    return nodes


def load_edges(path: str | Path = "graph/edges.yaml") -> list[dict]:
    candidate = Path(path)
    if not candidate.is_file():
        return []
    with open(candidate, "r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    edges = data.get("edges", []) if isinstance(data, dict) else []
    return edges if isinstance(edges, list) else []


def _passes_domain(node: dict, domain: str) -> bool:
    if domain == "both":
        return True
    return node.get("domain") == domain


def _is_core(node: dict) -> bool:
    return node.get("core") is True or node.get("layer") == "conventions/core"


def _neighbours(node_id: str, nodes_by_id: dict[str, dict], edges: list[dict]) -> list[str]:
    neighbours: list[str] = []
    node = nodes_by_id.get(node_id, {})
    for edge in node.get("edges", []) or []:
        if edge.get("relation") in TRAVERSABLE_RELATIONS and edge.get("target"):
            neighbours.append(edge["target"])
    for edge in edges:
        if edge.get("from") != node_id:
            continue
        if edge.get("relation") in TRAVERSABLE_RELATIONS and edge.get("to"):
            neighbours.append(edge["to"])
    return [neighbour for neighbour in neighbours if neighbour in nodes_by_id]


def select_nodes(
    nodes: list[dict],
    config: dict | None = None,
    intent: str = "",
    domain: str = "both",
    budget: int | None = None,
    edges: list[dict] | None = None,
) -> list[dict]:
    """Return selected nodes in load order, respecting domain and budget."""
    if domain not in VALID_DOMAINS:
        raise ValueError(f"invalid domain: {domain}")
    config = config or load_config()
    edges = edges or []
    if budget is None:
        budget = int(config.get("token_budget", 6000))

    nodes_by_id = {node["id"]: node for node in nodes if "id" in node}
    selected: list[dict] = []
    selected_ids: set[str] = set()
    total = 0

    def add(node: dict, allow_over_budget: bool = False) -> bool:
        nonlocal total
        node_id = node["id"]
        if node_id in selected_ids or not _passes_domain(node, domain) and not _is_core(node):
            return False
        cost = int(node.get("token_cost", 0) or 0)
        if not allow_over_budget and total + cost > budget:
            return False
        selected.append(node)
        selected_ids.add(node_id)
        total += cost
        return True

    # 1. Always load core nodes first (even when the domain filter is target).
    core_nodes = sorted(
        (node for node in nodes if _is_core(node)),
        key=lambda node: node["id"],
    )
    for node in core_nodes:
        add(node, allow_over_budget=True)

    # 2. Score every remaining candidate, cheapest first.
    def score(node: dict) -> tuple[float, str]:
        return (compute_node_cost(node, config, intent), node["id"])

    candidates = sorted(
        (node for node in nodes if node["id"] not in selected_ids),
        key=score,
    )

    # 3. Add direct neighbours of loaded nodes before unrelated cheap nodes.
    frontier: list[str] = []
    for node in list(selected):
        frontier.extend(_neighbours(node["id"], nodes_by_id, edges))

    while frontier:
        node_id = frontier.pop(0)
        if node_id in selected_ids:
            continue
        node = nodes_by_id.get(node_id)
        if node is None:
            continue
        if add(node):
            frontier.extend(_neighbours(node_id, nodes_by_id, edges))

    # 4. Fill remaining budget with cheapest candidates.
    for node in candidates:
        if node["id"] in selected_ids:
            continue
        add(node)

    return selected


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Navigate the lore graph")
    parser.add_argument("--intent", default="", help="Task intent / keywords")
    parser.add_argument("--domain", choices=VALID_DOMAINS, default="both")
    parser.add_argument("--budget", type=int, default=None, help="Token budget override")
    parser.add_argument("--nodes", default="graph/nodes.yaml")
    parser.add_argument("--generated", default="", help="Optional extra generated-layer file")
    parser.add_argument("--edges", default="graph/edges.yaml")
    parser.add_argument("--config", default="graph/config.yaml")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    args = parser.parse_args(argv)

    nodes = load_nodes(args.nodes, args.generated)
    config = load_config(args.config)
    selected = select_nodes(
        nodes,
        config=config,
        intent=args.intent,
        domain=args.domain,
        budget=args.budget,
        edges=load_edges(args.edges),
    )

    total = sum(int(node.get("token_cost", 0) or 0) for node in selected)
    if args.json:
        print(
            json.dumps(
                {
                    "intent": args.intent,
                    "domain": args.domain,
                    "selected": [node["id"] for node in selected],
                    "total_token_cost": total,
                },
                indent=2,
            )
        )
    else:
        print(f"intent: {args.intent or '(none)'}")
        print(f"domain: {args.domain}")
        for node in selected:
            print(
                f"  {node['id']}  layer={node.get('layer')} "
                f"domain={node.get('domain')} tokens={node.get('token_cost')}"
            )
        print(f"selected: {len(selected)} node(s)")
        print(f"total_token_cost: {total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
