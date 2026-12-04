# lore

**Switchback**: a graph-navigated, momentum-phased agentic loop system for autonomous codebase understanding and improvement.

## What This Is

`lore` combines three ideas into one self-improving agent harness:

1. **Karpathy's LLM Wiki pattern**: a persistent, compounding knowledge base that the agent reads and writes to, rather than re-deriving understanding from scratch every query (as with standard RAG).
2. **The Ralph ("until-done") loop**: bounded, iterative task execution with fresh context per run and state persisted to disk, not chat history.
3. **Graph-based rule navigation**: behavioral rules, conventions, and skills are organized as a weighted graph so the agent loads only the minimum-cost path of rules relevant to the current task, avoiding context bloat as the project's institutional knowledge grows.

The result is a harness that gets *smarter* over time (via the wiki), not just *busier* (via more loop iterations), while staying bounded in context cost no matter how large the accumulated knowledge base becomes.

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

Promotion between tiers is **evidence-gated, not automatic**. A pattern must repeat ≥K times (see `skills/promote/thresholds.yaml`) and be re-verified against ground truth (code, tests, git history, never other wiki pages) before it is baked into behavioral rules. This prevents the system from drifting by training on its own unverified output.

---

## Harness vs. Target

The graph indexes two separate domains, distinguished by a `domain` field on every node:

| Domain | What it is | Examples |
|---|---|---|
| `harness` | lore's own behavior layer | skill nodes, `conventions/core/` nodes |
| `target` | the codebase under study | generated `code` / `doc` nodes from the pilot repo |

The **pilot target** is LANLGeoMag, scoped to the `AE8/` directory only (`graph/pilot_scope.yaml`). The clone lives in `test_codebase_clones/` and is never modified by the loop. Decisions D1-D4 are recorded in `docs/decisions.md`.

---

## Architecture

```
lore/
├── CLAUDE.md                    # Thin root: identity, hard invariants, pointer to graph/
├── loop_thresholds.yaml         # Loop config: agent_command, timeout, gates, failure thresholds, protected paths
├── graph/
│   ├── nodes.yaml               # Canonical merged graph: harness + generated target nodes
│   ├── edges.yaml               # Agent-authored requires / applies_to / triggers edges (immutable to merge)
│   ├── edges.generated.yaml     # Generated implements / includes edges (replaced on every merge)
│   ├── config.yaml              # Cost-function weights (alpha/beta/gamma), slope map, confidence, token budget
│   └── pilot_scope.yaml         # Target scope + provenance (repo, commit SHA, last bootstrap)
├── scripts/
│   ├── bootstrap_graph.py       # Deterministic regex/brace-tracking seed parser (Phase 0)
│   ├── merge_graph_nodes.py     # Safe merge: preserves harness nodes and agent edges; generates edges
│   ├── validate_graph.py        # Graph validation; optional --check-sources against target files
│   ├── regen_target_graph.sh    # Reproducible regeneration driven by pilot_scope.yaml
│   ├── record_provenance.py     # Refresh target commit/date in pilot_scope.yaml (only on SHA change)
│   ├── cost_function.py         # Token estimation and node/path cost helpers
│   ├── navigate_graph.py        # Lowest-cost traversal: --intent, --domain, --explain
│   ├── check_wiki_schema.py     # Validates observation-page front-matter (see wiki/SCHEMA.md)
│   ├── validate_result.py       # Validates an iteration result JSON
│   ├── verify_iteration.py      # Independent post-iteration verification (does not trust agent self-reports)
│   ├── loop_thresholds.py       # Loader for the root loop_thresholds.yaml
│   └── loop.py                  # Loop driver: bounded iterations, phase gates, halt/demote, print-only rollback
├── skills/                      # One directory per skill, each with SKILL.md
│   ├── navigate/                # Calls scripts/navigate_graph.py to load the min-cost rule path
│   ├── bootstrap-graph/         # Phase 0: content dump → parse → merge → validate
│   ├── ingest-source/           # Reads a source, integrates into wiki/
│   ├── lint-wiki/               # Contradictions, orphans, stale claims, front-matter schema
│   ├── query-wiki/              # Answers questions by reading index.md + relevant pages
│   ├── help-me/                 # Phase-aware human-research question queue
│   ├── promote/                 # Evidence-gated wiki → conventions promotion (+ thresholds.yaml)
│   └── checkpoint/              # Git tag/rollback on promotion, phase change, failure
├── prompts/
│   └── iteration.md             # Prompt template the loop renders for each iteration
├── tasks/
│   └── queue.yaml               # Task queue: id, title, intent_keywords, scope, read_only, status, acceptance
├── wiki/
│   ├── index.md                 # Content-oriented catalog of all wiki pages
│   ├── log.md                   # Append-only, grep-able record of all operations
│   ├── questions.md             # Open help-me questions awaiting human research
│   ├── phase.yaml               # Single source of truth for phase and loop counters
│   ├── SCHEMA.md                # Observation-page front-matter schema
│   ├── iterations/              # Per-iteration result files (iter-<n>-result.json)
│   └── pages/
│       ├── observations/        # Raw, unverified, high-churn knowledge
│       └── verified/            # Re-verified, repeated-pattern knowledge
├── conventions/
│   ├── core/                    # Rarely-changing invariants, always loaded
│   └── domain/                  # Specific rules, loaded only when graph routes there
├── src/                         # lore package source
├── tests/                       # pytest suite (hermetic; fixtures use tmp_path)
├── test_codebase_clones/        # Pilot/test repos for calibrating the loop (never modified by the loop)
├── utils/
│   ├── create_content_dump.py   # Builds parser-ready content dumps
│   └── qad_gitingest.py         # Local gitingest replacement: tree digest + parser-ready --content dumps
├── .cache/                      # Gitignored staging artifacts from regeneration
├── pyproject.toml               # Project metadata (Python >=3.11, uv_build, pytest dev dependency)
└── docs/
    ├── blueprint_init.md        # Full architecture rationale
    ├── codebase_selection_init.md # Pilot-repo selection criteria
    ├── decisions.md             # Resolved decisions D1-D4
    └── first_run.md             # Runbook for the first supervised iteration
```

### Why graph-based navigation

As `conventions/` and `skills/` grow, preloading all of it into every agent turn reproduces the exact context-bloat problem the wiki pattern was meant to solve, just at a different layer. Instead, `graph/nodes.yaml` stores lightweight metadata (summary, token cost, triggers, slope, verification status) per node. The agent scores candidate neighbors *before* reading their full contents:

$$
\text{Cost}(u \to v) = \alpha \cdot \text{TokenSize}(v) + \beta \cdot \text{SlopePenalty}(\text{intent}, v) - \gamma \cdot \text{Confidence}(v)
$$

The weights, slope multipliers, confidence scores, intent boost and token budget live in `graph/config.yaml`, and the formula is implemented in `scripts/cost_function.py` and used by `scripts/navigate_graph.py`. The walk always includes `conventions/core/` and core harness nodes, accepts `--intent` keywords and a `--domain` filter, and loads only the lowest-cost nodes that fit the budget. Run it with `--explain` to see each selected node's cost components and the nodes rejected for budget. Everything except `conventions/core/` is evicted when the sub-task closes.

---

## The Loop: Three-Phase Momentum Model

An `until-done` loop that asks for human clarification on every ambiguity never reaches unattended operation. One that never asks compounds errors silently. `lore` resolves this with a phase-gated model, borrowed from the intuition of momentum in gradient descent: early "pushes" of human context help the loop escape bad local optima before it has enough grounded knowledge to run unassisted.

| Phase | Loop behavior | `help-me` role |
|---|---|---|
| **1 - Cold Start** | Short bursts, 1 task per run | **Synchronous, blocking** |
| **2 - Momentum Building** | Longer, chained bursts | **Semi-async**: logs to `questions.md`, keeps working on unblocked tasks |
| **3 - Autonomous / Overnight** | Full `--max-iterations`, unattended | **Fully async**: only hard blocks halt the loop |

Phase transitions are evidence-gated (≥K consecutive clean iterations, thresholds in `loop_thresholds.yaml`), and the system **automatically demotes itself** a phase if failures, contradictions or guard violations occur. Current phase and counters live in `wiki/phase.yaml`; `wiki/log.md` is the append-only audit trail, not the state.

### Anatomy of one iteration

1. **Pre-flight.** The loop refuses to start if `git status` shows uncommitted changes outside the allowlist (exit code 3, offending files named).
2. **Task selection.** It picks the first `pending` task in `tasks/queue.yaml` and renders `prompts/iteration.md` with `{task_id}`, `{iteration}`, `{phase}` and `{intent}`.
3. **Agent run.** It runs `agent_command` (a list, executed with `shell=False`) with a per-iteration timeout. On timeout the whole process group is killed.
4. **Guard check.** `git diff --name-only <pre-iteration-sha>` plus untracked files is compared against the allowlist and `protected_paths`. Any forbidden path halts the loop, demotes one phase, logs the offending files and leaves the task `pending`.
5. **Independent verification.** `scripts/verify_iteration.py` computes the outcome itself instead of trusting the agent's result JSON:
   - wiki front-matter validation of new or changed pages,
   - `validate_graph.py`,
   - `pytest`,
   - citation validity for every `path:line` citation in new observation pages,
   - the task's machine-checkable acceptance fields (for example `required_symbols`).

   A mismatch between claimed and computed values is logged and counts as a failure.
6. **Bookkeeping.** The task is marked `done` or `blocked`, the result is recorded, and the checkpoint step tags `checkpoint/iter-<n>` using an explicit path allowlist (never `git add -A`).
7. **Gates.** Thresholds are evaluated. On a breach the loop halts, writes the demotion to `wiki/phase.yaml`, appends an incident entry to `wiki/log.md` and **prints** the rollback command.

### Write boundaries

- **`protected_paths`** (in `loop_thresholds.yaml`) are forbidden for every task in every phase: `test_codebase_clones/`, `src/`, `scripts/`, `conventions/core/`, `CLAUDE.md` and `loop_thresholds.yaml`. A task can override this only with an explicit `allow_write` list.
- **Read-only tasks** (`read_only: true`) may write only to `wiki/`, `tasks/queue.yaml` and `graph/`. A task's `scope` grants read access, not write access.
- Writable tasks may write inside the allowlist (`wiki/`, `graph/`, `tasks/`, `prompts/`) plus their declared scope, minus protected paths.

### Agent launcher

`agent_command` in `loop_thresholds.yaml` is **intentionally committed as a stub**. Outside `--dry-run`, `loop.py` refuses to run until a real launcher is set. A proposed `opencode run --file "{prompt_file}" ...` launcher sits commented out next to the stub. See `docs/first_run.md`.

### Iteration contract

Each iteration must write `wiki/iterations/iter-<n>-result.json` with `test_failure_rate`, `new_contradictions`, `promotion_reverify_failures`, `verified_promotions` and a `summary` string. A missing or invalid result fails closed (halt and demote).

---

## Bootstrapping (Phase 0)

Before the first loop runs, the repo needs a deterministic initial graph, not an LLM-derived one, so it's reproducible and diffable:

```bash
scripts/regen_target_graph.sh
```

The script reads `graph/pilot_scope.yaml`, writes staging artifacts to the gitignored `.cache/` directory, then runs the content dump (`utils/qad_gitingest.py --content`), bootstrap, merge dry-run, real merge, provenance refresh and `validate_graph.py --check-sources`. It is idempotent: on a clean tree, a second run leaves `git status --short` empty. `last_bootstrap` in `graph/pilot_scope.yaml` is rewritten only when the target commit changes. If the target changed, review and commit the regenerated `graph/nodes.yaml` and `graph/edges.generated.yaml` before running again.

`bootstrap_graph.py` uses deterministic regex and brace tracking to partition the dump into nodes, with zero LLM calls: the same input always produces the same seed graph. It supports C/C++, Fortran, Python and Markdown, and emits function, declaration, include, macro (`#define`), struct, typedef, enum and subroutine nodes, with source line numbers. Macros are not expanded. Data and prose files (`.asc`, `.dat`, `.txt`) are ignored.

### Merge and edges

- `graph/nodes.yaml` is the canonical merged graph. The merge preserves every `conventions/*` and `skill` node and replaces only `code` and `doc` nodes.
- `graph/edges.yaml` is agent-authored and is **never** rewritten by a merge.
- `graph/edges.generated.yaml` is regenerated on every merge with `implements` edges (C definition → header declaration, matched by symbol) and `includes` edges (file → quoted local header; unresolved headers carry `resolved: false`).

### Validation

`scripts/validate_graph.py` checks for dangling edge targets, duplicate IDs, missing fields (including `domain`) and unknown layers. With `--check-sources` it also verifies that every target node's file exists and its symbol appears within a few lines of the recorded line number, which catches stale nodes after the target changes. The flag is opt-in so unit tests stay hermetic.

---

## Safety: Checkpointing & Rollback

Every meaningful event is git-tagged, not just committed:

| Event | Tag pattern |
|---|---|
| Graph bootstrap | `checkpoint/bootstrap` |
| Loop iteration complete | `checkpoint/iter-<n>` |
| Promotion (wiki → conventions) | `checkpoint/promote-<timestamp>` |
| Phase transition | `checkpoint/phase-<n>-<date>` |
| Development milestone (build-time only) | `checkpoint/dev-step<N>` |

`checkpoint/dev-step<N>` tags mark build milestones of the harness itself and are distinct from the loop's runtime tags.

If a run breaches a failure threshold (test failure rate, new contradictions, promotion re-verification failures, a forbidden-path write, a timeout, or an invalid result), the loop halts, demotes one phase, logs the incident and **prints** the rollback command. The loop driver never executes `git reset --hard` itself; a human or the checkpoint skill performs the rollback after inspecting the incident.

---

## Testing

```bash
uv run pytest -q
```

The suite is hermetic: fixtures use `tmp_path`, and the real `graph/` files are never written by tests. It covers the parser (including regression tests for `//***` banner comments and `#define` macros), merge immutability and idempotence, graph validation, wiki schema checks, result validation, iteration verification, navigation routing, and the loop driver (phase promotion and demotion, blocking-question stop, fail-closed results, forbidden-path halt in a temporary git repo, and timeout handling).

---

## Status

This repo is in **pilot calibration** and is **ready for its first supervised Phase 1 iteration**. The pilot graph (LANLGeoMag `AE8/`), the iteration contract, independent verification, write-boundary enforcement and the runbook are all in place. **No iteration has been started**, no

