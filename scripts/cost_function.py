"""Cost function for the lore graph navigation system.

Determines the "cost" (effort/tokens) associated with graph nodes
and transitions between them. Used by the phase/agent loop to prioritize
which nodes to explore first (low-slope / low-cost first).

Cost model:
  - token_cost: estimated tokens from text length (char/4 approx)
  - slope multiplier: steep/slope files cost more to traverse
  - domain proximity: related domains have lower transition cost
"""

from __future__ import annotations

from pathlib import Path


def est_tokens(text: str) -> int:
    """Estimate token count from character length.

    Deterministic char/4 approximation per OpenAI tokenizer conventions.
    No external tokenizer dependency needed.

    Args:
        text: Input text to estimate tokens for

    Returns:
        Minimum 1 token, estimated token count
    """
    return max(1, len(text) // 4)


def compute_node_cost(node: dict, depth_hint: int = 0) -> int:
    """Compute the total cost of a graph node.

    Combines token cost with slope-based navigation cost.

    The total cost = token_cost * slope_multiplier,
    where slope_multiplier depends on the node's slope_from_root.

    Args:
        node: Graph node dictionary with 'token_cost' and
              'slope_from_root' keys
        depth_hint: Hints about file depth from root (affects slope)

    Returns:
        Total computed cost (float/int)
    """
    token_cost = node.get("token_cost", est_tokens(node.get("summary", "")))

    slope = node.get("slope_from_root", "flat")

    # Slope-based cost multiplication
    # Shallow/flat files are cheap; deep/uphill files are expensive
    if slope == "flat":
        slope_multiplier = 1.0
    elif slope == "uphill":
        slope_multiplier = 2.0 + (depth_hint * 0.5)
    else:
        slope_multiplier = 1.5

    return token_cost * slope_multiplier


def path_cost(path: str, depth_hint: int = 0) -> dict:
    """Compute cost metadata for a file path.

    Used before node generation to prioritize which files to process
    first in the bootstrap loop.

    Args:
        path: File system path
        depth_hint: Hints about depth from root directory

    Returns:
        Dictionary with cost, tokens, and slope info
    """
    from scripts.bootstrap_graph import infer_slope, est_tokens

    triggers = infer_triggers(path)
    slope = infer_slope(path, depth_hint)
    # Estimate tokens from filename/path as a proxy
    estimated_tokens = est_tokens(Path(path).name)

    # Cost increases with slope (uphill = more expensive)
    if slope == "flat":
        multiplier = 1.0
    elif slope == "uphill":
        estimated_tokens *= 2.0 + (depth_hint * 0.5)
        multiplier = 1.0
    else:
        estimated_tokens *= 1.5
        multiplier = 1.0

    return {
        "path": path,
        "estimated_tokens": estimated_tokens,
        "slope": slope,
        "cost_multiplier": multiplier,
        "total_cost": estimated_tokens * multiplier,
        "triggers": triggers,
    }


def infer_triggers(path: str) -> list[str]:
    """Determine domain triggers from a file path.

    Args:
        path: File system path

    Returns:
        List of trigger domain names relevant to this file
    """
    DOMAIN_KEYWORDS = {
        "payment": ["payment", "checkout", "billing", "stripe", "invoice"],
        "auth": ["auth", "login", "token", "session", "oauth"],
        "ui": ["component", "view", "template", "render", "style"],
        "data": ["model", "schema", "migration", "db", "repository"],
        "infra": ["config", "deploy", "docker", "ci", "pipeline"],
    }

    stem = Path(path).name.lower()
    triggers = [Path(path).name]
    for domain, kws in DOMAIN_KEYWORDS.items():
        if any(kw in stem for kw in kws):
            triggers.append(domain)
    return sorted(set(triggers))


# Export commonly used symbols
__all__ = [
    "est_tokens",
    "compute_node_cost",
    "path_cost",
    "infer_triggers",
]
