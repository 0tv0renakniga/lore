# lore

**Switchback** — a graph-navigated, momentum-phased agentic loop system for autonomous codebase understanding and improvement.

## What This Is

`lore` combines three ideas into one self-improving agent harness:

1. **Karpathy's LLM Wiki pattern** — a persistent, compounding knowledge base that the agent reads and writes to, rather than re-deriving understanding from scratch every query (as with standard RAG).
2. **The Ralph ("until-done") loop** — bounded, iterative task execution with fresh context per run and state persisted to disk, not chat history.
3. **Graph-based rule navigation** — behavioral rules, conventions, and skills are organized as a weighted graph so the agent loads only the minimum-cost path of rules relevant to the current task, avoiding context bloat as the project's institutional knowledge grows.

The result is a harness that gets *smarter* over time (via the wiki), not just *busier* (via more loop iterations) — while staying bounded in context cost no matter how large the accumulated knowledge base becomes.

---

## Core Concept

Most agent harnesses separate two things that should actually be layered:

| Layer | Question it answers | Where it lives |
|---|---|---|
| **Behavior** | How should the agent act? | `CLAUDE.md`, `conventions/`, `skills/` |
| **Knowledge** | What does the agent know about this codebase? | `wiki/` |

`lore` treats these as a **three-tier memory hierarchy**, directly analogous to CPU cache levels:

| Tier | Analogous to | Update frequency | Source of truth |
|---|---|---|---|
| `wiki/pages/observations/` | L1 cache / RAM | Every iteration | Codebase, test runs, task diffs |
| `conventions/` (+ `CLAUDE.md`) | L2 cache / firmware | Periodic, evidence-gated | Repeated, re-verified wiki patterns |
| `wiki/questions.md` → human answers | External memory fetch | On-demand, async | Human research (`help-me`) |

Promotion between tiers is **evidence-gated, not automatic** — a pattern must repeat ≥K times and be re-verified against ground truth (code/tests/git history, never against other wiki pages) before it's baked into behavioral rules. This prevents the system from drifting by training on its own unverified output.

---

## Architecture

```
lore/
├── CLAUDE.md              # Thin root: identity, hard invariants, pointer to graph/
├── graph/
│   ├── nodes.yaml         # Canonical merged graph: harness + generated target nodes
│   ├── edges.yaml         # Agent-authored requires / applies_to / triggers edges
│   ├── edges.generated.yaml # Generated implements / includes edges (replaced on merge)
│   └── pilot_scope.yaml   # Target scope + provenance
├── scripts/
│   ├── bootstrap_graph.py # Deterministic content-dump + regex seed parser (Phase 0)
│   ├── merge_graph_nodes.py # Safe merge: preserves harness nodes and agent edges
│   ├── validate_graph.py  # Graph validation + optional --check-sources
│   ├── regen_target_graph.sh # Reproducible regeneration from pilot_scope.yaml
│   └── record_provenance.py # Refresh target commit/date in pilot_scope.yaml
├── skills/
│   ├── navigate.md        # A*-style traversal: load min-cost rule path only
│   ├── bootstrap-graph.md # Wraps bootstrap_graph.py for initial graph seeding
│   ├── ingest-source.md   # Reads a source, integrates into wiki/
│   ├── lint-wiki.md       # Health-checks: contradictions, orphans, stale claims
│   ├── query-wiki.md      # Answers questions by reading index.md + relevant pages
│   ├── help-me.md         # Async, non-blocking human-research question queue
│   ├── promote.md         # Evidence-gated wiki → conventions promotion
│   └── checkpoint.md      # Git tag/rollback on promotion, phase change, failure
├── wiki/
│   ├── index.md           # Content-oriented catalog of all wiki pages
│   ├── log.md             # Chronological, grep-able record of all operations
│   ├── questions.md       # Open help-me questions awaiting human research
│   └── pages/
│       ├── observations/  # Raw, unverified, high-churn knowledge
│       └── verified/      # Re-verified, repeated-pattern knowledge
├── conventions/
│   ├── core/              # Rarely-changing invariants, always loaded
│   └── domain/            # Specific rules, loaded only when graph routes there
├── src/                   # Project source code (ground truth)
├── test_codebase_clones/  # Pilot/test repos for calibrating the loop
├── utils/                 # Shared utilities:
│   ├── create_content_dump.py # Creates parser-ready content dump for bootstrap_graph.py
│   └── qad_gitingest.py      # Local tree digest + parser-ready --content dumps
├── pyproject.toml         # Project metadata (python >=3.11, uv_build)
└── docs/                  # Design docs and planning notes
```

### Why graph-based navigation

As `conventions/` and `skills/` grow, preloading all of it into every agent turn reproduces the exact context-bloat problem the wiki pattern was meant to solve, just at a different layer. Instead, `graph/nodes.yaml` stores lightweight metadata (summary, token cost, triggers, edge weights) per rule file. The agent scores candidate neighbors *before* reading their full contents:

$$
\text{Cost}(u \to v) = \alpha \cdot \text{TokenSize}(v) + \beta \cdot \text{SlopePenalty}(\text{intent}, v) - \gamma \cdot \text{Confidence}(v)
$$

It then walks the lowest-cost path from the current task to the rules it actually needs, loads only those, and evicts everything except `conventions/core/` once the sub-task closes.

---

## The Loop: Three-Phase Momentum Model

An `until-done` loop that asks for human clarification on every ambiguity never reaches unattended operation. One that never asks compounds errors silently. `lore` resolves this with a phase-gated model, borrowed from the intuition of momentum in gradient descent — early "pushes" of human context help the loop escape bad local optima before it has enough grounded knowledge to run unassisted.

| Phase | Loop behavior | `help-me` role |
|---|---|---|
| **1 — Cold Start** | Short bursts, 1 task per run | **Synchronous, blocking** |
| **2 — Momentum Building** | Longer, chained bursts | **Semi-async** — logs to `questions.md`, keeps working on unblocked tasks |
| **3 — Autonomous / Overnight** | Full `--max-iterations`, unattended | **Fully async** — only hard blocks halt the loop |

Phase transitions are evidence-gated (e.g., ≥K consecutive iterations with zero blocking questions), and the system **automatically demotes itself** a phase if contradictions or failures spike.

---

## Bootstrapping (Phase 0)

Before the first loop runs, the repo needs a deterministic initial graph — not an LLM-derived one, so it's reproducible and diffable:

```bash
scripts/regen_target_graph.sh
```

The script reads `graph/pilot_scope.yaml`, writes staging artifacts to the
gitignored `.cache/` directory, then runs the content dump, bootstrap, merge
dry-run, real merge, provenance refresh, and `validate_graph.py
--check-sources`. It is idempotent: on a clean tree, a second run leaves
`git status --short` empty. If the target changed, review and commit the
regenerated `graph/nodes.yaml` and `graph/edges.generated.yaml` before running
again.

`bootstrap_graph.py` uses deterministic regex/brace tracking to partition the
dump into nodes for C/C++, Python, Fortran, and Markdown — zero LLM calls, same
input always produces the same seed graph. `graph/nodes.yaml` is the canonical
merged graph: the merge preserves every `conventions/*` and `skill` node and
replaces only `code`/`doc` nodes. `graph/edges.yaml` is agent-authored and is
never rewritten by a merge. `graph/edges.generated.yaml` is regenerated on
every merge with `implements` and `includes` edges.

---

## Safety: Checkpointing & Rollback

Every meaningful event is git-tagged, not just committed:

| Event | Tag pattern |
|---|---|
| Graph bootstrap | `checkpoint/bootstrap` |
| Loop iteration complete | `checkpoint/iter-<n>` |
| Promotion (wiki → conventions) | `checkpoint/promote-<timestamp>` |
| Phase transition | `checkpoint/phase-<n>-<date>` |

If a Phase 3 overnight run breaches a failure threshold (test failure rate, new contradictions, promotion re-verification failures), the loop halts, automatically downgrades one phase, logs the incident, and prints the rollback command. The loop driver never executes `git reset --hard` itself; a human or the checkpoint skill performs the rollback after inspecting the incident.

---

## Status

This repo is in **pilot calibration**. See `docs/codebase_selection_init.md` for pilot-repo selection criteria and `docs/blueprint_init.md` for the full architecture rationale. For the first supervised loop run, follow `docs/first_run.md`.

