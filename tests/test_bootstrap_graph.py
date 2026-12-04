"""Tests for scripts/bootstrap_graph.py: C, Fortran, Python, Markdown parsing."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.bootstrap_graph import partition, to_yaml  # noqa: E402


def dump(path: str, content: str) -> str:
    return f"{'=' * 64}\nFile: {path}\n{'=' * 64}\n{content}\n"


def ids(nodes):
    return [node["id"] for node in nodes]


def test_c_definitions_declarations_and_includes():
    text = dump(
        "AE8/sample.c",
        """#include <stdio.h>
#include "project.h"

struct Coord { double x; };

typedef struct Particle { int id; } Particle;

void TRARA1(int n);
double TRARA2(int n) {
    fprintf(fp, "inside");
    return 1.0;
}

int main(){
    TRARA1(1);
    return 0;
}
""",
    )
    nodes = partition(text)
    kinds = {node["id"]: node["kind"] for node in nodes}
    assert kinds["AE8/sample.c::include:project.h"] == "include"
    assert "AE8/sample.c::include:stdio.h" not in kinds
    assert kinds["AE8/sample.c::Coord"] == "struct"
    assert kinds["AE8/sample.c::Particle"] == "typedef-struct"
    assert kinds["AE8/sample.c::TRARA1"] == "function-declaration"
    assert kinds["AE8/sample.c::TRARA2"] == "function"
    assert kinds["AE8/sample.c::main"] == "function"
    assert not any("fprintf" in node_id for node_id in kinds)


def test_c_rejects_calls_assignments_and_bare_keywords():
    text = dump(
        "AE8/edge.c",
        """int real_function(int x) { return x; }

x = foo(a);
return foo(a);
else fprintf(fp, "nope");
""",
    )
    node_ids = ids(partition(text))
    assert "AE8/edge.c::real_function" in node_ids
    assert not any(node_id.endswith("::foo") for node_id in node_ids)
    assert not any(node_id.endswith("::fprintf") for node_id in node_ids)


def test_c_slash_star_banner_comment_is_not_a_block_comment():
    """Regression: //**** banners must not open a /* block comment."""
    text = dump(
        "AE8/banner.c",
        """//***********************************************************************
//* banner text                                                          *
//***********************************************************************
#include "project.h"

int main(){
    strcpy(name, "x");
    printf("inside");
    return 0;
}
""",
    )
    nodes = partition(text)
    kinds = {node["id"]: node["kind"] for node in nodes}
    assert kinds["AE8/banner.c::include:project.h"] == "include"
    assert kinds["AE8/banner.c::main"] == "function"
    assert not any(node_id.endswith("::strcpy") for node_id in kinds)
    assert not any(node_id.endswith("::printf") for node_id in kinds)


def test_c_define_macros_are_nodes():
    """Regression: object-like and function-like #define macros are symbols."""
    text = dump(
        "AE8/macros.c",
        """#define TRUE 1
#define MAX(a,b) ((a)>(b)?(a):(b))
int main(){ return TRUE; }
""",
    )
    kinds = {node["id"]: node["kind"] for node in partition(text)}
    assert kinds["AE8/macros.c::macro:TRUE"] == "macro"
    assert kinds["AE8/macros.c::macro:MAX"] == "macro"
    assert kinds["AE8/macros.c::main"] == "function"


def test_c_prototype_and_definition_deduplicated_prefers_definition():
    text = dump(
        "AE8/dup.c",
        """double TRARA2(int n);
double TRARA2(int n) { return 1.0; }
""",
    )
    nodes = partition(text)
    trara = [node for node in nodes if node["id"] == "AE8/dup.c::TRARA2"]
    assert len(trara) == 1
    assert trara[0]["kind"] == "function"


def test_fortran_symbols():
    text = dump(
        "AE8/trmfun.for",
        """      SUBROUTINE TRARA1(DESCR,MAP,FL,BB0,E,F,N)
      END
      FUNCTION TRARA2(MAP,IL,IB)
      END
      PROGRAM MAIN
      END
""",
    )
    kinds = {node["id"]: node["kind"] for node in partition(text)}
    assert kinds["AE8/trmfun.for::TRARA1"] == "subroutine"
    assert kinds["AE8/trmfun.for::TRARA2"] == "function"
    assert kinds["AE8/trmfun.for::MAIN"] == "program"


def test_python_and_markdown():
    text = dump(
        "src/example.py",
        """def validate_cart(cart):
    return True

class CheckoutSession:
    pass
""",
    ) + dump("docs/README.md", "# Title\n\n## Section\n")
    kinds = {node["id"]: node["kind"] for node in partition(text)}
    assert kinds["src/example.py::validate_cart"] == "def"
    assert kinds["src/example.py::CheckoutSession"] == "class"
    assert kinds["docs/README.md::Title"] == "h1"
    assert kinds["docs/README.md::Section"] == "h2"


def test_output_is_deterministic_and_includes_domain():
    text = dump("AE8/sample.c", "int main(){ return 0; }\n")
    first = to_yaml(partition(text))
    second = to_yaml(partition(text))
    assert first == second
    assert 'domain: "target"' in first
    assert 'layer: "code"' in first
