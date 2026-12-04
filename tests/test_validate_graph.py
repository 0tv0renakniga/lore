"""Tests for scripts/validate_graph.py: all required failure modes."""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.validate_graph import check_sources, validate_graph  # noqa: E402


def base_node(node_id="core-invariants", **overrides):
    node = {
        "id": node_id,
        "layer": "conventions/core",
        "kind": "rule",
        "file": "conventions/core/invariants.md",
        "domain": "harness",
        "token_cost": 100,
        "summary": "invariants",
        "triggers": ["*"],
        "slope_from_root": "flat",
        "verified": True,
        "edges": [],
    }
    node.update(overrides)
    return node


def generated_node(node_id="target-fn", **overrides):
    node = {
        "id": node_id,
        "layer": "code",
        "kind": "function",
        "file": "AE8/file.c",
        "domain": "target",
        "token_cost": 20,
        "summary": "fn",
        "triggers": ["ae8"],
        "slope_from_root": "flat",
        "verified": False,
        "edges": [],
    }
    node.update(overrides)
    return node


def run(tmp_path, nodes, generated, edges=None):
    nodes_path = tmp_path / "nodes.yaml"
    generated_path = tmp_path / "nodes.generated.yaml"
    edges_path = tmp_path / "edges.yaml"
    nodes_path.write_text(yaml.safe_dump(nodes, sort_keys=False), encoding="utf-8")
    generated_path.write_text(yaml.safe_dump(generated, sort_keys=False), encoding="utf-8")
    edges_path.write_text(yaml.safe_dump({"edges": edges or []}, sort_keys=False), encoding="utf-8")
    return validate_graph(nodes_path, generated_path, edges_path)


def test_valid_graph_passes(tmp_path):
    errors = run(tmp_path, [base_node()], [generated_node()])
    assert errors == []


def test_duplicate_id_fails(tmp_path):
    errors = run(
        tmp_path,
        [base_node()],
        [generated_node("core-invariants")],
    )
    assert any("duplicate node id" in error for error in errors)


def test_missing_domain_fails(tmp_path):
    node = base_node()
    del node["domain"]
    errors = run(tmp_path, [node], [])
    assert any("missing required field" in error and "domain" in error for error in errors)


def test_unknown_layer_fails(tmp_path):
    errors = run(tmp_path, [base_node(layer="mystery")], [])
    assert any("unknown layer" in error for error in errors)


def test_dangling_inline_edge_fails(tmp_path):
    node = base_node(edges=[{"target": "does-not-exist", "relation": "requires"}])
    errors = run(tmp_path, [node], [])
    assert any("dangling inline edge" in error for error in errors)


def test_dangling_edges_file_endpoint_fails(tmp_path):
    errors = run(
        tmp_path,
        [base_node()],
        [],
        edges=[{"from": "core-invariants", "to": "missing-node", "relation": "requires"}],
    )
    assert any("dangling edge target" in error for error in errors)


def test_domain_mismatch_fails(tmp_path):
    errors = run(tmp_path, [base_node(domain="target")], [])
    assert any("expected 'harness'" in error for error in errors)


def test_check_sources_passes_on_real_symbol(tmp_path):
    target = tmp_path / "target"
    (target / "AE8").mkdir(parents=True)
    (target / "AE8" / "a.c").write_text(
        "line1\nint foo() {\n    return 0;\n}\n", encoding="utf-8"
    )
    nodes = [generated_node("AE8/a.c::foo", file="AE8/a.c", line=2)]
    assert check_sources(nodes, target) == []


def test_check_sources_flags_doctored_node(tmp_path):
    target = tmp_path / "target"
    (target / "AE8").mkdir(parents=True)
    (target / "AE8" / "a.c").write_text(
        "line1\nint foo() {\n    return 0;\n}\n", encoding="utf-8"
    )
    nodes = [generated_node("AE8/a.c::bar", file="AE8/a.c", line=2)]
    errors = check_sources(nodes, target)
    assert any("stale node" in error and "bar" in error for error in errors)


def test_check_sources_flags_missing_file(tmp_path):
    nodes = [generated_node("AE8/missing.c::foo", file="AE8/missing.c", line=2)]
    errors = check_sources(nodes, tmp_path)
    assert any("missing file" in error for error in errors)
