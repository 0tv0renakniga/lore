# conventions/core/invariants.md

Hard, always-loaded invariants for this project. These are never evicted
from context regardless of task, phase, or graph routing -- they are the
"flat ground floor" referenced in the Switchback blueprint.

This file is the canonical source; `CLAUDE.md` only summarizes and points
here. If the two ever disagree, this file wins, and the discrepancy should
be logged in `wiki/log.md` and fixed immediately.

---

## 1. Source-of-Truth Boundaries

- `src/` and `test_codebase_clones/` are ground truth. The agent reads
  from them freely but only writes to them inside an active `until-done`
  loop that has a defined completion condition (see `skills/navigate.md`
  entry criteria).
- `wiki/` is agent-owned. The agent writes it continuously; humans read it
  and may correct it, but should not be required to maintain it.
- `graph/nodes.yaml` entries with `layer: code` or `layer: doc` are
  regenerable output of `scripts/bootstrap_graph.py`. Never hand-edit
  them -- rerun the script instead. Agent-authored nodes/edges are
  additive and live separately (see `graph/edges.yaml`).

## 2. Verification Before Promotion

- A claim may only move from `wiki/pages/observations/` to
  `wiki/pages/verified/` (and therefore become eligible for promotion
  into `conventions/`) after it has been re-checked against ground truth:
  actual code, actual test runs, or actual git history.
- Re-verifying a claim by checking it against *other wiki pages* does not
  count as verification. This is the primary safeguard against the wiki
  compounding its own errors.
- Promotion requires the pattern to have been observed independently in
  at least **K** iterations (K defined in `skills/promote.md`), not just
  asserted once.

## 3. Checkpointing

- Every loop iteration, promotion event, and phase transition must be
  committed and git-tagged per `skills/checkpoint.md` before the agent
  continues to the next unit of work. No exceptions, including during
  Phase 3 unattended runs.
- Bad commits are never deleted outright during a rollback -- only the
  branch/HEAD pointer moves. History is preserved for post-mortem.

## 4. Phase-Gated `help-me` Behavior

- Phase 1 (Cold Start): `help-me` questions are synchronous and blocking.
  The agent must stop and wait for an answer before proceeding on the
  specific ambiguity.
- Phase 2 (Momentum Building): questions are logged to
  `wiki/questions.md`; the agent continues unblocked work in parallel.
- Phase 3 (Autonomous): fully async. Only a genuinely blocking ambiguity
  (one where continuing risks corrupting ground truth or conventions)
  may halt the loop.
- The agent must never silently guess on a question it would otherwise
  have escalated -- if in doubt whether something is "blocking," treat it
  as blocking.

## 5. Automatic Phase Demotion

- If, during any phase, contradiction counts or test-failure rates exceed
  the thresholds defined in `skills/lint-wiki.md` and `skills/promote.md`,
  the agent must downgrade the active phase by exactly one level, log the
  incident in `wiki/log.md`, and roll back per `skills/checkpoint.md`
  before resuming.
- The agent may not re-promote itself back to a higher phase in the same
  session it was demoted in. A fresh evidence window is required.

## 6. Context Discipline

- Do not preload `conventions/domain/`, `skills/*/`, or `wiki/pages/` in
  full. Use `skills/navigate.md` to score and load only the minimum-cost
  path of nodes relevant to the current task.
- After a sub-task closes, evict all loaded nodes except those in
  `conventions/core/` (this file and its siblings) from active context.

## 7. Honesty About Tooling and State

- Never claim a commit, tag, promotion, or rollback occurred unless it
  was actually executed and confirmed.
- If a required file referenced by the graph (e.g. a node's `file:`
  path) does not exist, flag it in `wiki/log.md` rather than fabricating
  its contents.
