# Skill: navigate

## Purpose

Select and load the smallest sufficient set of project rules, skills,
conventions, and wiki pages for a task.

This skill prevents context bloat. Do not preload every file under
`conventions/`, `skills/`, or `wiki/`. Instead, inspect lightweight graph
metadata first and hydrate full files only when needed.

## Trigger

Run this skill:

- at the start of every `until-done` iteration;
- when the task changes scope or touches a new subsystem;
- when a loaded rule points to a required dependency;
- when uncertainty remains after reading the currently loaded rule set.

## Inputs

Required:

- Task intent / completion condition
- Expected touched files, if known
- `graph/nodes.yaml`
- `graph/edges.yaml`
- `conventions/core/invariants.md` (always loaded)

Optional:

- Current phase from the latest `phase` entry in `wiki/log.md`
- Previous iteration's loaded-node list
- Test failures, stack traces, or git diff

## Hard Rules

1. Always load `conventions/core/invariants.md`.
2. Read metadata before reading full node bodies.
3. Prefer verified nodes over unverified observations when both are relevant.
4. Do not load a node merely because it exists or because it is adjacent.
5. Stop navigating as soon as the loaded constraints are sufficient to act.
6. On sub-task completion, evict all task-specific context and retain only
   core conventions plus the final task summary recorded on disk.
7. If a graph node points to a missing file, do not fabricate its contents.
   Log the defect to `wiki/log.md` and use `skills/help-me/SKILL.md` if it
   materially blocks the task.

## Procedure

### 1. Anchor the Task

Identify:

- the task's explicit completion condition;
- likely touched paths;
- task type: implementation, bug fix, refactor, test repair, documentation,
  ingestion, query, promotion, lint, or rollback;
- relevant keywords from the task, errors, file names, and test names.

Example anchor:

```text
Task: Fix checkout button failing after payment validation error.
Touched paths: src/checkout.py, tests/test_checkout.py
Keywords: checkout, payment, validation, UI
Completion: targeted tests pass; no unrelated behavior changes.
```plaintext

### 2. Load Graph Metadata Only

Read:

- `graph/nodes.yaml`
- `graph/edges.yaml`

Do not yet load every file referenced by matching nodes.

Identify candidate nodes by matching:

- exact file path;
- filename;
- directory;
- node `triggers`;
- task type;
- symbol name;
- relevant error/test keywords.

Always include:

```text
core-invariants
navigate-skill
```plaintext

### 3. Score Candidates

For each candidate node, estimate a priority score:

$
\text{Cost}(u \rightarrow v) =
\alpha \cdot \text{TokenCost}(v)
+ \beta \cdot \text{SlopePenalty}(v)
- \gamma \cdot \text{Confidence}(v)
- \delta \cdot \text{IntentAlignment}(v)
$

Use these practical defaults until pilot calibration replaces them:

| Factor | Practical interpretation |
|---|---|
| `TokenCost` | Prefer smaller rules/pages when equally relevant |
| `SlopePenalty` | `flat = 0`, `downhill = -1`, `uphill = +2` |
| `Confidence` | Prefer `verified: true`; unverified observations need stronger task alignment |
| `IntentAlignment` | Strongly favor exact path, symbol, test, or domain matches |

A node can be loaded despite high cost when it is explicitly required by an
already-loaded node or when it directly resolves a blocking uncertainty.

### 4. Hydrate the Minimum Sufficient Set

Read the full contents only of:

1. `conventions/core/invariants.md`;
2. the lowest-cost, high-alignment nodes;
3. required dependencies declared by `requires` relationships;
4. a specific wiki observation only if verified rules and source code do not
   resolve the relevant uncertainty.

Track loaded nodes in the current iteration record:

```markdown
### Navigation Record

- Task: `<task summary>`
- Anchor paths: `<paths>`
- Loaded nodes:
  - `<node-id>` — `<reason>`
- Skipped high-cost nodes:
  - `<node-id>` — `<reason>`
- Unresolved routing gaps:
  - `<gap, if any>`
```plaintext

Append this record to the current iteration section in `wiki/log.md`.

### 5. Expand Only When Justified

Expand to a neighbor only if at least one condition holds:

- the current node explicitly `requires` it;
- current tests/errors point to its path or trigger;
- it resolves an identified ambiguity;
- it contains a relevant safety constraint;
- the task scope has demonstrably entered that subsystem.

Do **not** expand solely because a node is connected in the graph.

### 6. Halt Early

Stop graph traversal when all are true:

- applicable invariants and conventions are loaded;
- task scope is understood enough to begin work;
- no known required edge remains unexplored;
- remaining candidates have lower relevance than their context cost.

Proceed with the active task loop.

## Output

The output of navigation is not a prose answer. It is:

1. a minimal active-context set;
2. a recorded Navigation Record in `wiki/log.md`;
3. a list of unresolved ambiguities, if any;
4. a decision to either:
   - proceed with the task;
   - invoke another specific skill;
   - invoke `help-me`; or
   - halt because a required file/constraint is missing.

## Eviction

At sub-task completion:

- retain only `conventions/core/` knowledge;
- preserve findings by writing them to `wiki/pages/observations/` or
  `wiki/log.md`;
- do not rely on chat context as persistent memory;
- re-run this skill if the next task has a different anchor.

## Failure Handling

| Condition | Action |
|---|---|
| Matching graph node has missing file | Log it; do not invent content |
| No graph node matches the task | Use source paths/tests as temporary anchors; create a candidate graph-update observation |
| Graph has contradictory edges/rules | Invoke `skills/lint-wiki/SKILL.md` before relying on the disputed rule |
| Ambiguity could change implementation direction | Invoke `skills/help-me/SKILL.md` according to current phase |
| Navigation exceeds context budget | Keep core + highest-alignment nodes; defer lower-priority nodes and log the truncation |
