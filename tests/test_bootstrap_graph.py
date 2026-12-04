"""pytest for bootstrap_graph.py — stdlib-only fixtures, deterministic output."""

import pytest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts.bootstrap_graph import partition, to_yaml


# --- Fixtures using File: marker format ---

@pytest.fixture
def python_fixture():
    """Python fixture with File: marker (used by partition)."""
    return """==============================================================================
File: test_fixture.py
============================================================================
def validate_cart(cart):
    return all(item.in_stock for item in cart)

def else_something():
    pass

class CheckoutSession:
    pass

x = foo(a);

return foo(a);
==============================================================================
"""


@pytest.fixture
def python_fixture_deterministic():
    """Python fixture for determinism testing (same format)."""
    return """==============================================================================
File: test_fixture2.py
============================================================================
def validate_cart(cart):
    return all(item.in_stock for item in cart

def return_something():
    pass

class CheckoutSession:
    pass
==============================================================================
"""


@pytest.fixture
def c_fixture():
    """C fixture with File: marker, mix of declarations, calls, includes."""
    return """==============================================================================
File: fixture.c
============================================================================
#include <stdio.h>
#include "project.h"

int main(int argc, char *argv[]) {
    fprintf(fp, "hello");
    return 0;
}

else fprintf(...);
x = foo(a);
return foo(a);
==============================================================================
"""


@pytest.fixture
def markdown_fixture():
    """Markdown fixture with File: marker."""
    return """==============================================================================
File: docs/README.md
============================================================================
# Table of Contents

## Introduction

Some text here.
==============================================================================
"""


# --- Tests for Python parsing ---

def test_python_non_declaration_prefix_skipped(python_fixture):
    """Bare 'else' should not produce a node; 'else_something' is allowed."""
    nodes = partition(python_fixture)
    names = [n["id"] for n in nodes]
    # 'else' bare function should be skipped (exact match in C_NON_DECLARATION_PREFIX_WORDS)
    assert "test_fixture.py::else" not in names
    # 'else_something' is a valid function name, should be included
    assert "test_fixture.py::else_something" in names


def test_python_assignment_skipped(python_fixture):
    """x = foo(a); should not produce a node."""
    nodes = partition(python_fixture)
    names = [n["id"] for n in nodes]
    assert "test_fixture.py::x" not in names


def test_python_return_skipped(python_fixture):
    """return foo(a); should not produce a node."""
    nodes = partition(python_fixture)
    names = [n["id"] for n in nodes]
    # 'return' as bare function should be skipped
    assert "test_fixture.py::return" not in names


def test_python_definition_included(python_fixture):
    """validate_cart and CheckoutSession should be included."""
    nodes = partition(python_fixture)
    names = [n["id"] for n in nodes]
    assert "test_fixture.py::validate_cart" in names
    assert "test_fixture.py::CheckoutSession" in names


def test_python_determinism(python_fixture_deterministic):
    """Running partition twice on the same fixture should produce identical node sets."""
    nodes1 = partition(python_fixture_deterministic)
    nodes2 = partition(python_fixture_deterministic)
    # Deterministic: same nodes in same order
    assert nodes1 == nodes2


# --- Tests for YAML output ---

def test_yaml_basic_structure():
    """to_yaml should produce valid YAML with expected fields."""
    nodes = [{"id": "test_fixture.py::b", "layer": "code", "kind": "def", "file": "test_fixture.py",
              "token_cost": 5, "summary": "hello", "triggers": [], "slope_from_root": "flat",
              "verified": False, "edges": []}]
    yaml_output = to_yaml(nodes)
    assert "- id:" in yaml_output
    assert 'layer: "code"' in yaml_output  # json.dumps produces quoted strings with space after colon


def test_yaml_determinism():
    """to_yaml should produce byte-identical output for the same nodes."""
    nodes = [{"id": "a::b", "layer": "code", "kind": "def", "file": "f.py",
         "token_cost": 5, "summary": "hello", "triggers": [], "slope_from_root": "flat",
         "verified": False, "edges": []}]
    yaml1 = to_yaml(nodes)
    yaml2 = to_yaml(nodes)
    assert yaml1 == yaml2


# --- C fixture tests ---

def test_c_no_fprintf_node(c_fixture):
    """The fixture should not produce an fprintf node inside function body."""
    nodes = partition(c_fixture)
    ids = [n["id"] for n in nodes]
    # fprintf inside main() function body should be skipped (brace balance)
    assert not any("fprintf" in i for i in ids)


def test_c_angle_include_excluded(c_fixture):
    """#include <stdio.h> angle include should not produce a node."""
    nodes = partition(c_fixture)
    ids = [n["id"] for n in nodes]
    # No stdio.h include node should appear
    assert not any("stdio.h" in i for i in ids)


def test_c_quoted_include_handled(c_fixture):
    """#include "project.h" quoted include should be handled (not crash)."""
    nodes = partition(c_fixture)
    assert isinstance(nodes, list)


# --- Edge case tests ---

def test_else_return_skipped():
    """Bare 'else' and 'return' function names should be skipped."""
    fixture = """==============================================================================
File: edge.py
============================================================================
def else():
    pass

def return_():
    pass

def normal_func():
    pass
==============================================================================
"""
    nodes = partition(fixture)
    names = [n["id"] for n in nodes]
    # Check if name starts with a non-declaration prefix word
    non_decl = {"else", "do", "return", "case", "goto", "break", "continue"}
    for name in names:
        base = name.split("::")[-1]
        # Check if the function name starts with a non-declaration word
        skipped = any(base.startswith(prefix + "_") or base == prefix for prefix in non_decl)
        # At minimum, 'else' and 'return_' should be filtered
        if base == "else" or base == "return_":
            assert False, f"Expected {base} to be skipped, names={names}"
    # normal_func should be included
    assert "edge.py::normal_func" in names


def test_assignment_and_return_skipped():
    """x = foo(a); and return foo(a); should not produce nodes."""
    fixture = """==============================================================================
File: edge2.py
============================================================================
def normal():
    pass

x = foo(a);

return foo(a);
==============================================================================
"""
    nodes = partition(fixture)
    names = [n["id"] for n in nodes]
    assert "edge2.py::x" not in names
    assert "edge2.py::return" not in names
    assert "edge2.py::normal" in names
