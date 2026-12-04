# LORE

## Unified Architecture Blueprint: Graph-Navigated, Momentum-Phased, Checkpointed Agentic Loop System
---

### 0. Naming the System

**"Switchback"** — a mountain road metaphor extends naturally: switchbacks are how you climb steep grades without a straight-line path burning all your fuel (context) at once, and you gain momentum before tackling the steepest grade (autonomous overnight runs).

---

### 1. The Three Layers, Now Graph-Native

Your navigation blueprint is the right fix, but it shouldn't apply *only* to behavioral rules — it should apply uniformly across **all three memory tiers** (wiki, conventions/skills, questions), since all three suffer the same bloat problem as they grow.

```
project/
├── .git/                      # version control = rollback substrate (see §8)
├── graph/
│   ├── nodes.yaml             # metadata index (id, summary, token_cost, triggers, edges)
│   └── edges.yaml             # explicit requires/applies_to/triggers relationships
├── CLAUDE.md                  # thin root: identity, invariants, pointer to graph/
├── scripts/
│   └── bootstrap_graph.py     # NEW: content-dump + regex deterministic seed parser (see §7)
├── skills/
│   ├── navigate.md            # A*-style traversal skill
│   ├── bootstrap-graph.md     # NEW: Phase 0 skill wrapping bootstrap_graph.py
│   ├── ingest-source.md
│   ├── lint-wiki.md
│   ├── query-wiki.md
│   ├── help-me.md
│   ├── promote.md             # wiki → convention promotion skill
│   └── checkpoint.md          # NEW: git tag/rollback skill (see §8)
├── wiki/
│   ├── index.md
│   ├── log.md
│   ├── questions.md            # open help-me questions (async, non-blocking)
│   └── pages/
│       ├── observations/       # raw, unverified, high-churn ("RAM")
│       └── verified/           # confirmed, repeated-pattern pages ("candidates for firmware")
└── conventions/
    ├── core/                   # rarely-changing invariants (the "flat ground floor")
    └── domain/                 # specific, loaded only when graph routes there ("steep hills")
```

**Key principle (unchanged):** CLAUDE.md is a thin root node in the graph — identity + hard invariants + pointer to `graph/nodes.yaml`. Everything else is reached via traversal, not preloaded.

---

### 2. Graph Schema

```yaml
# graph/nodes.yaml
- id: payment-ui-rules
  layer: conventions/domain
  summary: "Checkout button styling + accessibility requirements"
  token_cost: 1800
  triggers: ["checkout", "payment", "*.checkout.tsx"]
  slope_from_root: uphill
  verified: true
  last_confirmed: 2026-11-20
  edges:
    - target: ui-core-conventions
      weight: flat
    - target: legacy-billing-edge-cases
      weight: uphill
```

**Scoring function:**

$$
\text{Cost}(u \to v) = \alpha \cdot \text{TokenSize}(v) + \beta \cdot \text{SlopePenalty}(\text{intent}, v) - \gamma \cdot \text{Confidence}(v)
$$

The `−γ·Confidence(v)` term rewards routing toward **verified** pages over raw observations — the traversal algorithm itself enforces "prefer grounded knowledge."

**Eviction rule:** after a sub-task closes, drop everything except `core/` from active context.

---

### 3. The Momentum-Phased Lifecycle

Phase	Loop behavior	`help-me` role	Wiki state	Analogy
**Phase 1 — Cold Start** (iter 1–~5)	Short `until-done` bursts, 1 task per run	**Synchronous, blocking**	Lands in `observations/`	Ball at rest — needs a push
**Phase 2 — Momentum Building** (iter ~6–N)	Longer bursts, chained tasks	**Semi-async** — logs to `questions.md`, keeps working on unblocked tasks	Promotion engine starts; `verified/` grows	Ball rolling, occasional taps
**Phase 3 — Autonomous/Overnight** (steady state)	Full `--max-iterations` unattended runs	**Fully async, non-blocking** — only hard blocks halt loop	Traversal relies on `verified/` + `conventions/`	Ball has kinetic energy to clear ridges

**Phase transition gate (evidence-based, not time-based):**
```
promote_to_phase_2 WHEN:
  - ≥K consecutive iterations with zero blocking help-me calls
  - verified/ pages cover ≥X% of touched-file triggers in graph

promote_to_phase_3 WHEN:
  - conventions/core/ has stabilized (no edits in last N iterations)
  - lint-wiki finds zero unresolved contradictions for N iterations
```

System **demotes itself automatically** if drift reappears (e.g., contradiction burst or repeated failures) — like a learning-rate scheduler backing off on plateau.

---

### 4. The Promotion Engine ("firmware vs RAM")

```
skills/promote.md — runs on a slower cadence, not every iteration

TRIGGER: every N iterations OR explicit checkpoint OR pattern seen ≥K times

ALGORITHM:
  for page in wiki/pages/observations/:
      if page.repeated_count >= K AND page.contradicted_by == none:
          re_verify(page)              # re-read actual code/tests, NOT other wiki pages
          if re_verify.passes:
              move(page, wiki/pages/verified/)
              if page.scope == "behavioral":
                  append_or_update(conventions/, distilled(page))
                  update(graph/nodes.yaml, new_node)
              CHECKPOINT()              # NEW: tag the commit (see §8)
          else:
              flag_contradiction(page)  # route to help-me if unresolved
```

**Non-negotiable rule (unchanged):** `re_verify` must check against ground truth (code, tests, git history) — never against other wiki pages. This prevents the "trained on its own synthetic output" collapse mode.

---

### 5. Phase 0 — Bootstrap (NEW)

Before any `until-done` loop runs, the repo needs an initial, *deterministic* graph seed — otherwise iteration 1 starts with an empty graph and no routing information, forcing a full-context cold read every time.

**Pipeline:**

```
repo → utils/qad_gitingest.py --content → digest.txt → bootstrap_graph.py (regex parser) → graph/nodes.yaml (seed)
```

- `utils/qad_gitingest.py --content` flattens the scoped repo into a single text digest with `File: <path>` markers.
- `bootstrap_graph.py` partitions that digest **deterministically** — no LLM call, no variance between runs:
  - C/C++: includes, function definitions/declarations, struct/union/enum, typedefs, `#define` macros
  - Python: `^def `, `^class ` → one node per function/class
  - Fortran: `SUBROUTINE`, `FUNCTION`, `PROGRAM`
  - Markdown: `^#`, `^##`, etc. → one node per heading section
  - Heuristic `triggers` inferred from filename/path keywords (payment, auth, ui, data, infra)
  - Heuristic `slope_from_root` from path depth and naming (`core/util` → flat, `legacy/deprecated` → uphill)
  - Token cost estimated via `len(text)//4` (no tokenizer dependency)

This gives you a **reproducible starting graph** before the LLM ever touches the repo — the same input always produces the same seed graph, so you can diff/debug tuning changes against a stable baseline rather than LLM-nondeterminism.

I built and tested this script against a sample digest — it correctly partitions both Python defs/classes and Markdown headers into graph nodes with inferred triggers and slope:

**[bootstrap_graph.py](https://tritongpt.ucsd.edu/api/chat/file/4995f23f-ec17-4e8e-8a92-7def7be699e0)**

```
Usage:
  scripts/regen_target_graph.sh
```

Sample output on a toy checkout module (verified working):
```yaml
- id: "src/checkout.py::validate_cart"
  layer: code
  kind: def
  token_cost: 73
  triggers: ["checkout.py", "payment"]
  slope_from_root: flat
  verified: false
- id: "docs/architecture.md::Edge Cases"
  layer: doc
  kind: h2
  token_cost: 12
  triggers: ["architecture.md"]
  slope_from_root: flat
  verified: false
```

**`skills/bootstrap-graph.md`:**
```markdown
# Skill: bootstrap-graph

TRIGGER: project has no graph/nodes.yaml, or user requests re-seed

STEPS:
1. Run `scripts/regen_target_graph.sh` (content dump + bootstrap + merge + validate)
2. Review the regenerated `graph/nodes.yaml` and `graph/edges.generated.yaml`
3. Load generated nodes; do NOT hand-edit — this file is regenerable, deterministic output
4. Agent reviews seed nodes, infers coarse edges (flat/uphill) between related nodes
   based on shared triggers (e.g., same directory, same domain keyword)
5. Commit: `git add graph/ && git commit -m "chore: bootstrap graph seed"`
6. CHECKPOINT (tag: checkpoint/bootstrap) — see skills/checkpoint.md
7. Proceed to Phase 1 cold-start loop
```

This directly answers your point 3: the content dump + regex gives a **deterministic, repeatable partition** of the project, independent of any LLM run-to-run variance, to seed the graph before the agent loop begins.

---

### 6. Git-Based Rollback Mechanism (NEW)

Since the project is under version control, every meaningful state transition gets a **tag**, not just a commit — tags give named, stable rollback points that survive future commits (unlike branch HEAD, which moves).

**Tagging convention:**

| Event | Tag pattern | When created |
|---|---|---|
| Graph bootstrap | `checkpoint/bootstrap` | Once, Phase 0 |
| Each `until-done` iteration completes | `checkpoint/iter-<n>` | End of every loop iteration |
| Promotion event (wiki → conventions) | `checkpoint/promote-<YYYYMMDD-HHMM>` | Each `promote.md` run |
| Phase transition | `checkpoint/phase-<1	2	3>-<date>` | On phase gate pass |
| Lint pass with zero contradictions | `checkpoint/lint-clean-<date>` | Each clean `lint-wiki.md` run |

**`skills/checkpoint.md`:**
```markdown
# Skill: checkpoint

## Tag (call at end of every iteration / promotion / phase change)
git add -A
git commit -m "<event-type>: <short description>"
git tag checkpoint/<event-type>-<identifier>

## Rollback (call when lint/tests detect a bad promotion or iteration cascade)
1. Identify last known-good tag:
     git tag --list "checkpoint/*" --sort=-creatordate | head -5
2. Confirm failure scope:
     - Single bad iteration → print `git reset --hard checkpoint/iter-<n-1>` (human/checkpoint skill executes it)
     - Bad promotion (conventions corrupted) → print `git reset --hard checkpoint/promote-<last-good>`
     - Cascading Phase 3 failure → print `git reset --hard checkpoint/phase-<prev>-<date>`
3. After rollback:
     - Append incident entry to wiki/log.md (what failed, which tag restored)
     - Force-downgrade current phase by one level (Phase 3 → Phase 2, etc.)
     - Re-run lint-wiki.md before resuming loop
4. Do NOT delete the bad commits — leave them reachable (reflog / unreferenced)
   for post-mortem; only move HEAD/branch pointer.
```

**Trigger conditions for auto-rollback (Phase 3 specifically):**
```
IF (overnight run) AND (
    test_failure_rate_last_K_iters > threshold
    OR lint-wiki finds >M new contradictions since last checkpoint
    OR promote.md re_verify failure rate spikes
):
    HALT loop
    ROLLBACK to last checkpoint/promote-* or checkpoint/phase-*
    DOWNGRADE phase by 1
    LOG incident
    (do not resume autonomously — require next session to confirm restart)
```

This is the direct fix for the error-compounding risk during unattended Phase 3 runs: rather than letting a bad promotion propagate across hours of iterations, the system has a **named, git-native escape hatch** back to the last verified-good state, paired with an automatic phase demotion so it doesn't immediately re-trigger the same failure mode.

---

### 7. Putting It All Together — Full Lifecycle, End to End

```
┌─ PHASE 0: BOOTSTRAP (once) ───────────────────────────────────┐
│ qad_gitingest --content → digest.txt → bootstrap_graph.py → nodes.yaml │
│ commit + tag checkpoint/bootstrap                              │
└─────────────────────────────────────────────────────────────┘
                              │
┌─ ONE ITERATION (repeats, phase-dependent behavior) ───────────┐
│ 1. Anchor: identify touched files / task intent                │
│ 2. Navigate graph/ (A*-style, metadata only) → minimal rule set│
│ 3. Load only selected nodes (payment-ui-rules, core, etc.)     │
│ 4. Execute task (edit → test → fail → fix) — Ralph pattern     │
│ 5. On ambiguity:                                                │
│      Phase 1 → blocking help-me                                │
│      Phase 2/3 → log to questions.md, continue unblocked work  │
│ 6. On completion/max-iter: write observation to wiki/          │
│ 7. Evict high-slope/task-specific nodes; keep core              │
│ 8. Commit + tag checkpoint/iter-<n>                             │
│ 9. [Every N iters] promote.md → re-verify against ground truth │
│      → conventions/ + graph updated → tag checkpoint/promote-* │
│ 10. [Every N iters] lint-wiki.md → contradictions? phase gates?│
│ 11. IF failure thresholds breached → ROLLBACK (skills/checkpoint)│
│      → downgrade phase → log incident → halt for review        │
└─────────────────────────────────────────────────────────────┘
```

---


