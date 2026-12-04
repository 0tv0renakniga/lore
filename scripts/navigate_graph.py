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

from scripts.cost_function import compute_node_cost, confidence_score, intent_penalty  # noqa: E402

VALID_DOMAINS = ("harness", "target", "both")
TRAVERSABLE_RELATIONS = {"requires", "applies_to", "triggers"}

DEFAULT_EXPLAIN = False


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


def load_config(path: str | Path | None = None) -> dict:
    """Load cost configuration, merged over DEFAULT_CONFIG."""
    config = {
        "alpha": 1.0,
        "beta": 50.0,
        "gamma": 30.0,
        "slope_multipliers": {
            "flat": 1.0,
            "slope": 1.25,
            "uphill": 1.6,
            "steep": 2.2,
        },
        "confidence": {
            "verified": 1.0,
            "unverified": 0.35,
            "contradicted": 0.0,
        },
        "token_budget": 6000,
        "intent_boost": 25.0,
    }
    config_path = Path(path) if path is not None else Path("graph/config.yaml")
    if config_path.is_file():
        with open(config_path, "r", encoding="utf-8") as handle:
            loaded = yaml.safe_load(handle) or {}
        for key in ("alpha", "beta", "gamma", "token_budget", "intent_boost"):
            if key in loaded:
                config[key] = loaded[key]
        for key in ("slope_multipliers", "confidence"):
            if key in loaded and isinstance(loaded[key], dict):
                config[key].update(loaded[key])
    return config


def est_tokens(text: str) -> int:
    """Deterministic char/4 token estimate (minimum 1)."""
    return max(1, len(text) // 4)


def _slope(node: dict) -> str:
    return node.get("slope_from_root", "flat") or "flat"


def confidence_score(node: dict, config: dict | None = None) -> float:
    """Return the confidence score for a node."""
    config = config or load_config()
    table = config.get("confidence", config.get("confidence", {"verified": 1.0, "unverified": 0.35, "contradicted": 0.0}))
    if node.get("verified") is True:
        return float(table.get("verified", 1.0))
    status = str(node.get("status", "")).lower()
    if status == "verified":
        return float(table.get("verified", 1.0))
    if status == "contradicted":
        return float(table.get("contradicted", 0.0))
    return float(table.get("unverified", 0.35))


def intent_penalty(node: dict, intent: str, config: dict | None = None) -> float:
    """Return the intent penalty (negative means a discount)."""
    config = config or DEFAULT_CONFIG
    words = {word.lower() for word in intent.replace("/", " ").replace("-", " ").split() if word}
    if not words:
        return float(config.get("beta", 50.0))
    triggers = {str(trigger).lower() for trigger in node.get("triggers", [])}
    if not triggers:
        return float(config.get("beta", 50.0))
    matches = sum(1 for word in words if any(word in trigger for trigger in triggers))
    if matches:
        return -float(config.get("intent_boost", 25.0)) * matches
    return float(config.get("beta", 50.0))


def compute_node_cost(node: dict, config: dict | None = None, intent: str = "") -> float:
    """Compute the traversal cost of a node."""
    config = config or load_config()
    token_cost = float(node.get("token_cost", est_tokens(node.get("summary", ""))))
    slope = _slope(node)
    slope_multiplier = float(
        config.get("slope_multipliers", {}).get(slope, 1.0)
    )
    cost = float(config.get("alpha", 1.0)) * token_cost * slope_multiplier
    cost += intent_penalty(node, intent, config)
    cost -= float(config.get("gamma", 30.0)) * confidence_score(node, config)
    return cost


def path_cost(path: str, depth_hint: int = 0, config: dict | None = None) -> dict:
    """Compute cost metadata for a file path before node generation."""
    from scripts.bootstrap_graph import est_tokens as _est_tokens, infer_slope

    config = config or load_config()
    triggers = infer_triggers(path)
    slope = infer_slope(path, depth_hint)
    estimated_tokens = _est_tokens(Path(path).name)
    multiplier = float(
        config.get("slope_multipliers", DEFAULT_CONFIG["slope_multipliers"]).get(slope, 1.0)
    )
    return {
        "path": path,
        "estimated_tokens": estimated_tokens,
        "slope": slope,
        "cost_multiplier": multiplier,
        "total_cost": estimated_tokens * multiplier,
        "triggers": triggers,
    }


def infer_triggers(path: str) -> list[str]:
    """Determine domain triggers from a file path."""
    stem = Path(path).name.lower()
    triggers = [Path(path).name]
    for domain, keywords in DOMAIN_KEYWORDS.items():
        if any(keyword in stem for keyword in keywords):
            triggers.append(domain)
    return sorted(set(triggers))


DOMAIN_KEYWORDS = {
    "payment": ["payment", "checkout", "billing", "stripe", "invoice"],
    "auth": ["auth", "login", "token", "session", "oauth"],
    "ui": ["component", "view", "template", "render", "style"],
    "data": ["model", "schema", "migration", "db", "repository"],
    "infra": ["config", "deploy", "docker", "ci", "pipeline"],
}


def select_nodes(
    nodes: list[dict],
    config: dict | None = None,
    intent: str = "",
    domain: str = "both",
    budget: int | None = None,
    edges: list[dict] | None = None,
    *,
    explain: bool = False,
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
        cost = compute_node_cost(node, config, intent)
        if not allow_over_budget and total + cost > budget:
            return False
        selected.append(node)
        selected_ids.add(node_id)
        total += cost
        return True

    # Score helper for the explanation display
    def score(node: dict) -> tuple[float, str]:
        c = compute_node_cost(node, config, intent)
        cf = confidence_score(node, config)
        ip = intent_penalty(node, intent, config)
        slope = node.get("slope_from_root", "flat") or "flat"
        return (c, f"tokens={node.get('token_cost')} slope={slope} conf={cf:.2f} penalty={ip:.1f}")

    # 1. Always load core nodes first (even when the domain filter is target).
    core_nodes = sorted(
        (node for node in nodes if _is_core(node)),
        key=lambda node: node["id"],
    )
    for node in core_nodes:
        add(node, allow_over_budget=True)

    # 2. Score every remaining candidate, cheapest first.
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

    # Print explanation after selection
    if explain:
        print(f"\n--- Explain: {len(selected)} node(s) selected ---")
        # Show core nodes first
        print("Core nodes:")
        for node in core_nodes:
            if node["id"] in selected_ids:
                c, desc = score(node)
                print(f"  {node['id']}: {desc}")
        # Show selected non-core nodes
        print("Selected candidates:")
        for node in candidates:
            if node["id"] in selected_ids:
                c, desc = score(node)
                print(f"  {node['id']}: {desc}")
        # Show frontier that were considered but not selected
        print("Frontier considered but excluded:")
        # Recompute frontier from selected
        frontier_selected: set[str] = set()
        for node in selected:
            frontier_selected.update(
                n
                for n in _neighbours(node["id"], nodes_by_id, edges)
                if n not in selected_ids
            )
        # Also add candidates not selected
        not_selected = [n for n in candidates if n["id"] not in selected_ids]
        # Sort by cost and show cheapest 5
        not_sorted = sorted(not_selected, key=lambda n: compute_node_cost(n, config, intent))
        for node in not_sorted[:5]:
            c, desc = score(node)
            print(f"  {node['id']}: {desc}")
        # Summary
        print(f"\nTotal token cost: {total}")
        print(f"Budget: {budget}")
        # Per-node breakdown
        print("\nNode cost breakdown:")
        for node in selected:
            c, desc = score(node)
            print(f"  {node['id']}: {desc}")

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
    parser.add_argument(
        "--explain", action="store_true", help="Show per-node cost breakdown"
    )
    args = parser.parse_args(argv)

    nodes = load_nodes(args.nodes, args.generated)
    selected = select_nodes(
        nodes,
        intent=args.intent,
        domain=args.domain,
        budget=args.budget,
        edges=load_edges(args.edges),
        explain=args.explain,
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
