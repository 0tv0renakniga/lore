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
- `domain` filter: `harness|target|both` (default: `both`)

Optional:

- Current phase from the latest `phase` entry in `wiki/log.md`
- Previous iteration's loaded-node list
- Test failures, stack traces, or git diff

## Hard Rules

1. Always load `conventions/core/invariants.md` (domain: `harness`) first.
2. Read metadata before reading full node bodies.
3. Prefer verified nodes over unverified observations when both are relevant.
4. Do not load a node merely because it exists or because it is adjacent.
5. Stop navigating as soon as the loaded constraints are sufficient to act.
6. On sub-task completion, evict all task-specific context and retain only
   core conventions plus the final task summary recorded on disk.
7. If a graph node points to a missing file, do not fabricate its contents.
   Log the defect to `wiki/log.md` and use `skills/help-me/SKILL.md` if it
   materially blocks the task.
8. Nodes with `domain: harness` are always included; nodes with `domain: target`
   are included only when the `--domain` filter is `target` or `both`.
9. The `--domain` flag defaults to `both`, meaning both harness and target nodes
   are loaded.

## Procedure

### 0. Run the Traversal Script

Use the script rather than hand-scanning the graph:

```bash
python scripts/navigate_graph.py \
  --intent "<task intent / keywords>" \
  --domain harness|target|both
```

It always loads `conventions/core/` (and `core: true` harness nodes), then
walks the cheapest intent-relevant neighbours within the token budget, and
prints the selected node IDs plus the total token cost. Cost weights live in
`graph/config.yaml`; the implementation is `scripts/navigate_graph.py`, which
imports `scripts/cost_function.py`.

### 1. Load Metadata

Read `graph/nodes.yaml` and `graph/nodes.generated.yaml`, and check each node's
`domain` field:

- If `--domain harness`: only load nodes with `domain: harness`
- If `--domain target`: only load nodes with `domain: target`
- If `--domain both` (default): load all nodes

Always include `conventions/core/invariants.md` regardless of domain filter,
since it is the core invariants rule.

### 2. Load Node Bodies

For each selected node:

- If the node's `file:` target exists, load and display its contents.
- If the file does not exist, log a defect to `wiki/log.md` and continue.
- If the node's `kind` is `skill` or `convention`, display the `summary` field
  rather than the full file body (unless explicitly requested).

### 3. Follow Edges

For each loaded node, inspect its `edges:` list (or inline `edges` in the node).

- Follow `requires` edges to load dependent nodes (respecting the domain filter).
- Follow `applies_to` edges to load scoping nodes.
- Do not follow edges that would load nodes outside the domain filter.

### 4. Act on Sufficient Constraints

When the loaded nodes provide enough information to answer the task intent:

- Stop loading additional nodes.
- Record the final summary.
- Evict task-specific context from memory.

### 5. Evict and Summarize

After sub-task completion:

- Evict all task-specific context from memory.
- Retain only core conventions (`conventions/core/invariants.md`) plus the
  final task summary recorded on disk.
- If any defects were logged during navigation, append them to `wiki/log.md`.

