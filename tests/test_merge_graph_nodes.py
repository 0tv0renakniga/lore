"""Tests for scripts/merge_graph_nodes.py: immutability, idempotence, counts."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import scripts.merge_graph_nodes as merge_module  # noqa: E402
from scripts.merge_graph_nodes import merge_graph  # noqa: E402


@pytest.fixture(autouse=True)
def isolate_generated_edges(tmp_path, monkeypatch):
    """Keep every test's generated edges out of the real graph directory."""
    monkeypatch.setattr(
        merge_module, "DEFAULT_GENERATED_EDGES", tmp_path / "edges.generated.yaml"
    )


def immutable_nodes():
    return [
        {
            "id": "core-invariants",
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
        },
        {
            "id": "navigate-skill",
            "layer": "skill",
            "kind": "procedure",
            "file": "skills/navigate/SKILL.md",
            "domain": "harness",
            "token_cost": 100,
            "summary": "navigate",
            "triggers": ["navigate"],
            "slope_from_root": "flat",
            "verified": True,
            "edges": [{"target": "core-invariants", "relation": "requires", "weight": "flat"}],
        },
    ]


def generated_nodes(*ids):
    return [
        {
            "id": node_id,
            "layer": "code",
            "kind": "function",
            "file": f"AE8/{node_id}.c",
            "domain": "target",
            "token_cost": 20,
            "summary": node_id,
            "triggers": ["ae8"],
            "slope_from_root": "flat",
            "verified": False,
            "edges": [],
        }
        for node_id in ids
    ]


def edge_source_nodes():
    def node(node_id, kind, file, line):
        return {
            "id": node_id,
            "layer": "code",
            "kind": kind,
            "file": file,
            "line": line,
            "domain": "target",
            "token_cost": 10,
            "summary": node_id,
            "triggers": ["ae8"],
            "slope_from_root": "flat",
            "verified": False,
            "edges": [],
        }

    return [
        node("AE8/a.c::foo", "function", "AE8/a.c", 1),
        node("AE8/a.h::foo", "function-declaration", "AE8/a.h", 2),
        node("AE8/a.c::include:a.h", "include", "AE8/a.c", 3),
    ]


def write_yaml(path: Path, data):
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def setup_paths(tmp_path, current, source):
    nodes_path = tmp_path / "nodes.yaml"
    edges_path = tmp_path / "edges.yaml"
    source_path = tmp_path / "source.yaml"
    write_yaml(nodes_path, current)
    edges_path.write_text("edges:\n  - from: navigate-skill\n    to: core-invariants\n", encoding="utf-8")
    write_yaml(source_path, source)
    return nodes_path, edges_path, source_path


def test_merge_preserves_immutable_nodes_and_edges(tmp_path, monkeypatch):
    monkeypatch.setattr(merge_module, "git_is_dirty", lambda *args, **kwargs: False)
    nodes_path, edges_path, source_path = setup_paths(
        tmp_path, immutable_nodes(), generated_nodes("target-0")
    )
    edges_before = edges_path.read_bytes()

    merge_graph(nodes_path=nodes_path, source_path=source_path, edges_path=edges_path, allow_dirty=True)

    merged = yaml.safe_load(nodes_path.read_text(encoding="utf-8"))
    merged_by_id = {node["id"]: node for node in merged}
    for original in immutable_nodes():
        assert merged_by_id[original["id"]] == original
    assert edges_path.read_bytes() == edges_before
    assert set(merged_by_id) == {"core-invariants", "navigate-skill", "target-0"}


def test_merging_twice_is_byte_identical(tmp_path, monkeypatch):
    monkeypatch.setattr(merge_module, "git_is_dirty", lambda *args, **kwargs: False)
    nodes_path, edges_path, source_path = setup_paths(
        tmp_path, immutable_nodes(), generated_nodes("target-0", "target-1")
    )

    merge_graph(nodes_path, source_path, edges_path, allow_dirty=True)
    first = nodes_path.read_bytes()
    merge_graph(nodes_path, source_path, edges_path, allow_dirty=True)
    second = nodes_path.read_bytes()

    assert first == second


def test_generated_edges_are_idempotent_and_agent_edges_untouched(tmp_path, monkeypatch):
    monkeypatch.setattr(merge_module, "git_is_dirty", lambda *args, **kwargs: False)
    nodes_path, edges_path, source_path = setup_paths(
        tmp_path, immutable_nodes(), edge_source_nodes()
    )
    edges_before = edges_path.read_bytes()
    generated_edges = tmp_path / "edges.generated.yaml"

    merge_graph(
        nodes_path,
        source_path,
        edges_path,
        generated_edges_path=generated_edges,
        allow_dirty=True,
    )
    first = generated_edges.read_bytes()
    merge_graph(
        nodes_path,
        source_path,
        edges_path,
        generated_edges_path=generated_edges,
        allow_dirty=True,
    )
    second = generated_edges.read_bytes()

    assert first == second
    assert edges_path.read_bytes() == edges_before
    data = yaml.safe_load(first)
    relations = [edge["relation"] for edge in data["edges"]]
    assert relations.count("implements") == 1
    assert relations.count("includes") == 1
    assert all(edge.get("generated") is True for edge in data["edges"])


def test_dry_run_reports_counts_without_writing(tmp_path, monkeypatch):
    monkeypatch.setattr(merge_module, "git_is_dirty", lambda *args, **kwargs: False)
    nodes_path, edges_path, source_path = setup_paths(
        tmp_path, immutable_nodes(), generated_nodes("target-0", "target-1", "target-2")
    )
    before = nodes_path.read_bytes()

    summary = merge_graph(
        nodes_path, source_path, edges_path, dry_run=True, allow_dirty=True
    )
    assert summary["added"] == 3
    assert summary["removed"] == 0
    assert summary["unchanged"] == 0
    assert nodes_path.read_bytes() == before

    merge_graph(nodes_path, source_path, edges_path, allow_dirty=True)
    second = merge_graph(
        nodes_path, source_path, edges_path, dry_run=True, allow_dirty=True
    )
    assert second["added"] == 0
    assert second["unchanged"] == 3


def test_stale_generated_nodes_are_removed(tmp_path, monkeypatch):
    monkeypatch.setattr(merge_module, "git_is_dirty", lambda *args, **kwargs: False)
    current = immutable_nodes() + generated_nodes("old-0", "old-1")
    nodes_path, edges_path, source_path = setup_paths(
        tmp_path, current, generated_nodes("new-0")
    )

    summary = merge_graph(nodes_path, source_path, edges_path, allow_dirty=True)

    assert summary["added"] == 1
    assert summary["removed"] == 2
    merged = yaml.safe_load(nodes_path.read_text(encoding="utf-8"))
    assert {node["id"] for node in merged if node["layer"] == "code"} == {"new-0"}


def test_refuses_dirty_tree_without_allow_dirty(tmp_path, monkeypatch):
    monkeypatch.setattr(merge_module, "git_is_dirty", lambda *args, **kwargs: True)
    nodes_path, edges_path, source_path = setup_paths(
        tmp_path, immutable_nodes(), generated_nodes("target-0")
    )

    with pytest.raises(RuntimeError, match="refusing to merge"):
        merge_graph(nodes_path, source_path, edges_path, allow_dirty=False)

    summary = merge_graph(nodes_path, source_path, edges_path, allow_dirty=True)
    assert summary["added"] == 1


def test_rejects_generated_node_in_immutable_layer(tmp_path, monkeypatch):
    monkeypatch.setattr(merge_module, "git_is_dirty", lambda *args, **kwargs: False)
    bad = generated_nodes("bad-0")
    bad[0]["layer"] = "skill"
    nodes_path, edges_path, source_path = setup_paths(tmp_path, immutable_nodes(), bad)

    with pytest.raises(ValueError, match="immutable layer"):
        merge_graph(nodes_path, source_path, edges_path, allow_dirty=True)
