# Skill: promote

## Purpose

Promote an observation from `wiki/pages/observations/` to `conventions/` (or `skills/`)
after verifying it meets the repeat_count threshold and has no contradictions. This
is the critical gate that moves candidate observations into the verified convention
set, enabling autonomous graph navigation and loop progression.

## Trigger

Run:

- after an observation has been logged with `repeat_count >= minimum_repeat_count`;
- after ground-truth verification against code/tests/git history;
- before a phase gate (Phase 1 → 2 requires K repeats, Phase 2 → 3 requires L repeats);
- when `scope: behavioral` claims are accumulated and need distillation into conventions.

## Steps

### 1. Check thresholds

Read `skills/promote/thresholds.yaml` for `minimum_repeat_count` and the
current phase's repeat requirement. If the observation's `repeat_count` is
insufficient, stop and label status `stale`.

### 2. Verify against ground truth

Re-verify the observation claim by inspecting **code, tests, and git history**.
Never promote based on wiki-internal cross-references alone. Required evidence:

- `evidence` field references a file:line or commit that supports the claim;
- No contradictions found in the codebase;
- `scope: behavioral` claims must have at least `minimum_repeat_count` independent
  examples in the codebase.

### 3. Move to verified

If verification succeeds:

- Move the page from `wiki/pages/observations/` to `wiki/pages/verified/`;
- If `scope: behavioral`, distill into a new file in `conventions/domain/` (or
  create one). The convention file must follow the front-matter schema in
  `wiki/SCHEMA.md`;
- Add or update the graph node/edge: kind `convention` or `skill` gets a node
  with `id: c-<filename>`, `layer: conventions/domain`, `domain: harness`, and
  triggers from the observation;
- Run the checkpoint skill and tag `checkpoint/promote-<YYYYMMDD-HHMM>`.

### 4. If verification fails

Mark the observation `contradicted`, move it to `wiki/pages/observations/` with
status `contradicted`, and do **not** promote. Tag with
`checkpoint/promote-<YYYYMMDD-HHMM>` as a recorded incident.

## Graph node addition

On successful promotion, add/ensure these nodes exist in `graph/nodes.yaml`:

- Convention node: `id: c-<basename>`, `layer: conventions/domain`,
  `domain: harness`, `kind: convention`, `file: <convention-path>`,
  `triggers: [observation-id]`, `scope: <scope>`, `status: verified`
- Skill node (if promoting to skills/): `id: s-<basename>`, `layer: skill`,
  `domain: harness`, `kind: procedure`, with edges from relevant convention
  nodes.

