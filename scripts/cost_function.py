"""Cost function for the lore graph navigation system.

Cost model (see graph/config.yaml):

    cost(u -> v) = alpha * token_cost(v) * slope_multiplier(v)
                 + beta  * intent_penalty(intent, v)
                 - gamma * confidence(v)

Lower cost means a node is more attractive. Verified nodes are cheaper than
unverified nodes with the same size and relevance, so routing prefers them.
"""

from __future__ import annotations

from pathlib import Path

import yaml

DEFAULT_CONFIG: dict = {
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

DEFAULT_CONFIG_PATH = Path("graph/config.yaml")


def load_config(path: str | Path | None = None) -> dict:
    """Load cost configuration, merged over DEFAULT_CONFIG."""
    config = {
        "alpha": DEFAULT_CONFIG["alpha"],
        "beta": DEFAULT_CONFIG["beta"],
        "gamma": DEFAULT_CONFIG["gamma"],
        "slope_multipliers": dict(DEFAULT_CONFIG["slope_multipliers"]),
        "confidence": dict(DEFAULT_CONFIG["confidence"]),
        "token_budget": DEFAULT_CONFIG["token_budget"],
        "intent_boost": DEFAULT_CONFIG["intent_boost"],
    }
    config_path = Path(path) if path is not None else DEFAULT_CONFIG_PATH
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
    config = config or DEFAULT_CONFIG
    table = config.get("confidence", DEFAULT_CONFIG["confidence"])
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
        return 0.0
    triggers = {str(trigger).lower() for trigger in node.get("triggers", [])}
    if not triggers:
        return float(config.get("beta", 50.0))
    matches = sum(1 for word in words if any(word in trigger for trigger in triggers))
    if matches:
        return -float(config.get("intent_boost", 25.0)) * matches
    return float(config.get("beta", 50.0))


def compute_node_cost(node: dict, config: dict | None = None, intent: str = "") -> float:
    """Compute the traversal cost of a node."""
    config = config or DEFAULT_CONFIG
    token_cost = float(node.get("token_cost", est_tokens(node.get("summary", ""))))
    slope = _slope(node)
    slope_multiplier = float(
        config.get("slope_multipliers", DEFAULT_CONFIG["slope_multipliers"]).get(slope, 1.0)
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


DOMAIN_KEYWORDS = {
    "payment": ["payment", "checkout", "billing", "stripe", "invoice"],
    "auth": ["auth", "login", "token", "session", "oauth"],
    "ui": ["component", "view", "template", "render", "style"],
    "data": ["model", "schema", "migration", "db", "repository"],
    "infra": ["config", "deploy", "docker", "ci", "pipeline"],
}


def infer_triggers(path: str) -> list[str]:
    """Determine domain triggers from a file path."""
    stem = Path(path).name.lower()
    triggers = [Path(path).name]
    for domain, keywords in DOMAIN_KEYWORDS.items():
        if any(keyword in stem for keyword in keywords):
            triggers.append(domain)
    return sorted(set(triggers))


__all__ = [
    "DEFAULT_CONFIG",
    "confidence_score",
    "compute_node_cost",
    "est_tokens",
    "infer_triggers",
    "intent_penalty",
    "load_config",
    "path_cost",
]
