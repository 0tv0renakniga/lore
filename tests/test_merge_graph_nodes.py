"""Tests for scripts/merge_graph_nodes.py: immutability, idempotence, counts."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import scripts.merge_graph_nodes as merge_module  # noqa: E402
from scripts.merge_graph_nodes import merge_graph  # noqa: E402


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


def generated_nodes(count=2):
    return [
        {
            "id": f"target-{index}",
            "layer": "code",
            "kind": "function",
            "file": f"AE8/file{index}.c",
            "domain": "target",
            "token_cost": 20,
            "summary": f"target {index}",
            "triggers": ["ae8"],
            "slope_from_root": "flat",
            "verified": False,
            "edges": [],
        }
        for index in range(count)
    ]


def write_yaml(path: Path, data):
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def test_merge_never_modifies_immutable_nodes_or_edges(tmp_path, monkeypatch):
    monkeypatch.setattr(merge_module, "git_is_dirty", lambda *args, **kwargs: False)
    nodes_path = tmp_path / "nodes.yaml"
    edges_path = tmp_path / "edges.yaml"
    source_path = tmp_path / "source.yaml"
    generated_path = tmp_path / "nodes.generated.yaml"

    write_yaml(nodes_path, immutable_nodes())
    edges_path.write_text("edges:\n  - from: navigate-skill\n    to: core-invariants\n", encoding="utf-8")
    write_yaml(source_path, generated_nodes())

    nodes_before = nodes_path.read_bytes()
    edges_before = edges_path.read_bytes()

    merge_graph(
        nodes_path=nodes_path,
        generated_path=generated_path,
        edges_path=edges_path,
        source_path=source_path,
        allow_dirty=True,
    )

    assert nodes_path.read_bytes() == nodes_before
    assert edges_path.read_bytes() == edges_before
    merged = yaml.safe_load(generated_path.read_text(encoding="utf-8"))
    assert {node["id"] for node in merged} == {"target-0", "target-1"}
    assert all(node["domain"] == "target" for node in merged)


def test_merging_twice_is_byte_identical(tmp_path, monkeypatch):
    monkeypatch.setattr(merge_module, "git_is_dirty", lambda *args, **kwargs: False)
    nodes_path = tmp_path / "nodes.yaml"
    edges_path = tmp_path / "edges.yaml"
    source_path = tmp_path / "source.yaml"
    generated_path = tmp_path / "nodes.generated.yaml"

    write_yaml(nodes_path, immutable_nodes())
    edges_path.write_text("edges: []\n", encoding="utf-8")
    write_yaml(source_path, generated_nodes())

    merge_graph(nodes_path, generated_path, edges_path, source_path, allow_dirty=True)
    first = generated_path.read_bytes()
    merge_graph(nodes_path, generated_path, edges_path, source_path, allow_dirty=True)
    second = generated_path.read_bytes()

    assert first == second


def test_dry_run_reports_counts_without_writing(tmp_path, monkeypatch):
    monkeypatch.setattr(merge_module, "git_is_dirty", lambda *args, **kwargs: False)
    nodes_path = tmp_path / "nodes.yaml"
    edges_path = tmp_path / "edges.yaml"
    source_path = tmp_path / "source.yaml"
    generated_path = tmp_path / "nodes.generated.yaml"

    write_yaml(nodes_path, immutable_nodes())
    edges_path.write_text("edges: []\n", encoding="utf-8")
    write_yaml(source_path, generated_nodes(3))

    summary = merge_graph(
        nodes_path, generated_path, edges_path, source_path, dry_run=True, allow_dirty=True
    )
    assert summary["added"] == 3
    assert summary["removed"] == 0
    assert summary["unchanged"] == 0
    assert not generated_path.exists()

    merge_graph(nodes_path, generated_path, edges_path, source_path, allow_dirty=True)
    second = merge_graph(
        nodes_path, generated_path, edges_path, source_path, dry_run=True, allow_dirty=True
    )
    assert second["added"] == 0
    assert second["unchanged"] == 3


def test_refuses_dirty_tree_without_allow_dirty(tmp_path, monkeypatch):
    monkeypatch.setattr(merge_module, "git_is_dirty", lambda *args, **kwargs: True)
    nodes_path = tmp_path / "nodes.yaml"
    edges_path = tmp_path / "edges.yaml"
    source_path = tmp_path / "source.yaml"
    generated_path = tmp_path / "nodes.generated.yaml"
    write_yaml(nodes_path, immutable_nodes())
    edges_path.write_text("edges: []\n", encoding="utf-8")
    write_yaml(source_path, generated_nodes())

    with pytest.raises(RuntimeError, match="refusing to merge"):
        merge_graph(nodes_path, generated_path, edges_path, source_path, allow_dirty=False)

    summary = merge_graph(
        nodes_path, generated_path, edges_path, source_path, allow_dirty=True
    )
    assert summary["added"] == 2


def test_rejects_generated_node_in_immutable_layer(tmp_path, monkeypatch):
    monkeypatch.setattr(merge_module, "git_is_dirty", lambda *args, **kwargs: False)
    nodes_path = tmp_path / "nodes.yaml"
    edges_path = tmp_path / "edges.yaml"
    source_path = tmp_path / "source.yaml"
    generated_path = tmp_path / "nodes.generated.yaml"
    write_yaml(nodes_path, immutable_nodes())
    edges_path.write_text("edges: []\n", encoding="utf-8")
    bad = generated_nodes(1)
    bad[0]["layer"] = "skill"
    write_yaml(source_path, bad)

    with pytest.raises(ValueError, match="immutable layer"):
        merge_graph(nodes_path, generated_path, edges_path, source_path, allow_dirty=True)
