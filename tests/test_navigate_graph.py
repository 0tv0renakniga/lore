"""Tests for scripts/navigate_graph.py: domain filters, budgets, verified routing."""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.navigate_graph import main, select_nodes  # noqa: E402


def make_node(node_id, *, layer, domain, tokens, triggers, verified, kind="def", edges=None):
    return {
        "id": node_id,
        "layer": layer,
        "domain": domain,
        "kind": kind,
        "file": f"src/{node_id}.py",
        "token_cost": tokens,
        "summary": node_id,
        "triggers": triggers,
        "slope_from_root": "flat",
        "verified": verified,
        "edges": edges or [],
    }


def config(**overrides):
    base = {
        "alpha": 1.0,
        "beta": 50.0,
        "gamma": 30.0,
        "slope_multipliers": {"flat": 1.0},
        "confidence": {"verified": 1.0, "unverified": 0.35, "contradicted": 0.0},
        "token_budget": 1000,
        "intent_boost": 25.0,
    }
    base.update(overrides)
    return base


CORE = make_node(
    "core-invariants",
    layer="conventions/core",
    domain="harness",
    tokens=100,
    triggers=["*"],
    verified=True,
    kind="rule",
)
SKILL = make_node(
    "navigate-skill",
    layer="skill",
    domain="harness",
    tokens=100,
    triggers=["navigate"],
    verified=True,
    kind="procedure",
)
TARGET = make_node(
    "checkout-target",
    layer="code",
    domain="target",
    tokens=100,
    triggers=["checkout"],
    verified=True,
)


def test_verified_beats_unverified_in_routing():
    verified = make_node(
        "checkout-verified",
        layer="code",
        domain="target",
        tokens=100,
        triggers=["checkout"],
        verified=True,
    )
    unverified = make_node(
        "checkout-unverified",
        layer="code",
        domain="target",
        tokens=100,
        triggers=["checkout"],
        verified=False,
    )
    selected = select_nodes(
        [CORE, verified, unverified],
        config=config(),
        intent="checkout",
        domain="both",
        budget=250,
    )
    ids = [node["id"] for node in selected]
    assert "core-invariants" in ids
    assert "checkout-verified" in ids
    assert "checkout-unverified" not in ids


def test_token_budget_is_respected():
    nodes = [CORE] + [
        make_node(
            f"target-{index}",
            layer="code",
            domain="target",
            tokens=100,
            triggers=["checkout"],
            verified=False,
        )
        for index in range(5)
    ]
    selected = select_nodes(nodes, config=config(), intent="checkout", domain="both", budget=250)
    assert sum(node["token_cost"] for node in selected) <= 250


def test_conventions_core_always_included_for_target_domain():
    selected = select_nodes(
        [CORE, SKILL, TARGET],
        config=config(),
        intent="checkout",
        domain="target",
    )
    ids = [node["id"] for node in selected]
    assert "core-invariants" in ids
    assert "navigate-skill" not in ids
    assert "checkout-target" in ids


def test_domain_filter_harness_excludes_target():
    selected = select_nodes(
        [CORE, SKILL, TARGET],
        config=config(),
        intent="navigate",
        domain="harness",
    )
    ids = [node["id"] for node in selected]
    assert {"core-invariants", "navigate-skill"} <= set(ids)
    assert "checkout-target" not in ids


def test_cli_prints_selected_ids_and_total_cost(tmp_path, capsys):
    nodes = [CORE, SKILL, TARGET]
    nodes_path = tmp_path / "nodes.yaml"
    edges_path = tmp_path / "edges.yaml"
    config_path = tmp_path / "config.yaml"
    nodes_path.write_text(yaml.safe_dump(nodes, sort_keys=False), encoding="utf-8")
    edges_path.write_text("edges: []\n", encoding="utf-8")
    config_path.write_text(yaml.safe_dump(config(), sort_keys=False), encoding="utf-8")

    code = main(
        [
            "--nodes",
            str(nodes_path),
            "--generated",
            str(tmp_path / "missing.yaml"),
            "--edges",
            str(edges_path),
            "--config",
            str(config_path),
            "--intent",
            "checkout",
            "--domain",
            "target",
        ]
    )
    assert code == 0
    output = capsys.readouterr().out
    assert "core-invariants" in output
    assert "checkout-target" in output
    assert "total_token_cost:" in output
