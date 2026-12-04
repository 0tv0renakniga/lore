# Wiki Log

This is the append-only chronological audit trail for `lore`.

It records what the system did, what evidence it used, which files changed,
which checkpoints were created, and what follow-up is required. Do not rewrite
older entries to hide mistakes, failures, or changed conclusions. Add a newer
entry that references and corrects earlier information.

---

## Logging Rules

1. Append new events under **Events** in chronological order.
2. Use ISO-8601 timestamps with timezone offsets when available.
3. Use the canonical heading format:

   ```markdown
   ## [<ISO-8601 timestamp>] <event-type> | <short title>
   ```
4. Include the current phase, scope, affected files/pages, evidence or command
   results, and next action where relevant.
5. Supported event types:

   ```text
   bootstrap
   iteration
   ingest
   query
   lint
   promote
   help-me
   phase
   checkpoint
   incident
   rollback
   ```
6. Never claim a command, test, commit, tag, rollback, or promotion completed
   unless it was actually run and confirmed.
7. Use consistent headings so recent activity can be inspected with:

   ```bash
   grep "^## \[" wiki/log.md | tail -20
   ```
---

## Current Operating Phase

**Default:** Phase 1 — Cold Start

The current phase is defined by the most recent `phase` event below.

| Current phase | Set by event | Date | Notes |
|---|---|---|---|
| Phase 1 — Cold Start | Initial default | Not yet recorded | Blocking `help-me` behavior applies until a phase event changes this. |

---

## Event Templates

### Bootstrap

```markdown
## [<timestamp>] bootstrap | <repository or domain name>

- Phase: <1|2|3>
- Target repository: `<path or identifier>`
- Commit hash: `<hash>`
- Content dump: `<path or external identifier>`
- Included/excluded scope: <summary>
- Generated nodes: <count>
- Generated edges: <count>
- Parser limitations: <limitations or none>
- Files changed:
  - `<path>`
- Checkpoint tag: `<tag>`
- Follow-up:
  - <next action>
```
### Iteration

```markdown
## [<timestamp>] iteration | <short task title>

- Phase: <1|2|3>
- Iteration: <number>
- Completion condition: <condition>
- Result: completed | partial | failed | blocked
- Navigation nodes loaded:
  - `<node-id>`
- Files changed:
  - `<path>`
- Tests/checks:
  - `<command>` — <result>
- Observations recorded:
  - `<wiki page>`
- Checkpoint tag: `<tag or none>`
- Follow-up:
  - <next action>
```
### Ingest

```markdown
## [<timestamp>] ingest | <short source title>

- Phase: <1|2|3>
- Source type: <code | test | git | document | user-answer | task-result | incident>
- Source: `<path, URL, commit, test command, or question ID>`
- Pages created/updated:
  - `<wiki path>`
- Claims added: <count>
- Contradictions flagged: <count>
- Follow-up: <lint | help-me | promotion candidate | none>
```
### Lint

```markdown
## [<timestamp>] lint | <scope>

- Phase evaluated: <1|2|3>
- Structural defects: <count>
- Claims re-verified: <count>
- Confirmed: <count>
- Contradicted: <count>
- Inconclusive/unverifiable: <count>
- Stale claims: <count>
- Demotion triggered: yes | no
- Files/pages changed:
  - `<path>`
- Required follow-up:
  - <action>
```
### Promotion

```markdown
## [<timestamp>] promote | <topic>

- Phase: <1|2|3>
- Candidate observation: `<path>`
- Repeat count: <count>
- Verification result: confirmed | contradicted | inconclusive | stale
- Ground-truth evidence:
  - `<path, command/result, commit, or user decision>`
- Verified page: `<path or none>`
- Convention/skill changes:
  - `<path or none>`
- Graph changes:
  - `<node or edge ID>`
- Checkpoint tag: `<tag or none>`
```
### Help-Me

```markdown
## [<timestamp>] help-me | <short question title>

- Phase: <1|2|3>
- Question ID: `<Q-...>`
- Status: open | blocking | answered | superseded | closed
- Task: <task summary>
- Why it matters: <impact>
- Blocks: <task/path or none>
- Follow-up: <await answer | continue unblocked work | ingest answer>
```
### Phase Change

```markdown
## [<timestamp>] phase | <old phase> -> <new phase>

- Previous phase: <1|2|3>
- New phase: <1|2|3>
- Gate evidence:
  - <evidence>
- Lint status: clean | warnings | failed
- Open blocking questions: <count>
- Checkpoint tag: `<tag>`
- Follow-up:
  - <action>
```
### Incident or Rollback

```markdown
## [<timestamp>] incident | <short title>

- Phase before/after: <n> -> <n>
- Trigger: <test spike | contradiction spike | failed promotion | manual>
- Failed scope: <iteration | promotion | phase>
- Restored checkpoint: `<tag>`
- Preserved state: <stash reference, diff path, or none>
- Affected paths/pages:
  - `<path>`
- Follow-up:
  - <lint | help-me | manual review | new task>
## Events

<!-- Append all real events below this line. -->
## [2026-12-04T10:26:06+0000] checkpoint | Step 2: bootstrap graph parser rewrite

- Phase: 2
- Commit hash: 0a5ab15
- Changes: parser rewrite with C++ support, non-declaration prefix word skip, include quoting (#include "..." but not <...>), pytest test fixture created with 12 tests covering else/fprintf/x=foo(a)/return foo(a)/real defs/real defs/quoted includes/angle includes, pyproject.toml dev dependency added
- Tests: 12/12 passing
- Checkpoint tag: checkpoint/step2
- Follow-up:
  - Step 3: cost function implementation
```
## [2026-12-04T10:27:18+0000] checkpoint | Step 3: cost function module

- Phase: 2
- Commit hash: e0567e3
- Changes: cost function module with token estimation (char/4 approx), node cost computation (token_cost * slope_multiplier), and path prioritization (flat/uphill cost multipliers), path_cost() for file preprocessing, infer_triggers() re-exported
- New file: scripts/cost_function.py
- Follow-up:
  - Step 4: final report generation
```
## [2026-12-04T10:35:03+0000] checkpoint | Step 4: promotion skill

- Phase: 2
- Commit hash: pending
- Changes: skills/promote/SKILL.md with repeat_count threshold and ground-truth verification; skills/promote/thresholds.yaml with minimum_repeat_count=3 and phase gates; wiki/SCHEMA.md with observation front-matter schema; scripts/check_wiki_schema.py stdlib validator; tests/test_check_wiki_schema.py with 7 tests (1 valid + 2 invalid fixtures); lint-wiki/SKILL.md updated with schema validation check F
- New files: scripts/check_wiki_schema.py, wiki/SCHEMA.md, skills/promote/SKILL.md, skills/promote/thresholds.yaml
- Tests: 7/7 passing (schema checker accepts valid, rejects invalid)
- Checkpoint tag: checkpoint/step4
- Follow-up:
  - Step 5: safe graph merge (decisions later resolved in `docs/decisions.md`)
```

## Baseline

- CLAUDE.md: 2287 chars → 572 tokens
- conventions/core/invariants.md: 3954 chars → 989 tokens
- Combined: 6241 chars → 1560 tokens (chars/4)


## [2026-12-04T10:44:50+0000] checkpoint | Step 5: safe graph merge

- Phase: 2
- Commit hash: 4c1241e
- Changes: merge_graph_nodes.py and validate_graph.py implemented; domain field (harness|target) added to all nodes; one promote-skill node and core-invariants convention node added with real edges; merge is idempotent on fixtures; validate_graph passes on current graph
- New files: scripts/merge_graph_nodes.py, scripts/validate_graph.py
- Tests: immutability, idempotence, dry-run counts, validation failures (pre-existing duplicates in AE8/ repo data noted)
- Checkpoint tag: checkpoint/step5
- Follow-up:
  - Step 6: pilot scope and real Phase 0
## [2026-12-04T03:46:03] loop | simulated failure
- Phase before/after: 1 -> 1
- Trigger: simulated_failure
- Failed scope: loop
- Restored checkpoint: checkpoint/step5
- Preserved state: none
- Affected paths: wiki/phase.yaml, wiki/log.md
- Follow-up: revert to last good checkpoint, review iteration results

## [2026-12-04T03:50:52] loop | simulated failure
- Phase before/after: 1 -> 1
- Trigger: simulated_failure
- Failed scope: loop
- Restored checkpoint: checkpoint/iter-2
- Preserved state: none
- Affected paths: wiki/phase.yaml, wiki/log.md
- Follow-up: revert to last good checkpoint, review iteration results


## [2026-12-04T00:00:00Z] incident | audit correction: prior completion claims were not verified

- Phase before/after: 1 -> 1
- Trigger: audit evidence gate
- Failed scope: phase
- Restored checkpoint: none (working tree preserved)
- Preserved state: all prior work retained; corrections appended below
- Affected paths:
  - `graph/nodes.yaml`, `graph/nodes.generated.yaml` (had been overwritten by destructive tests)
  - `scripts/bootstrap_graph.py` (C/Fortran support had been claimed but was absent)
  - `scripts/loop.py`, `loop_thresholds.yaml` (stub config and missing gates)
  - `tests/` (destructive tests replaced with isolated fixtures)
- Corrections:
  - The earlier Step 2/3/4/5 entries overstate what was verified. The test count was 19, not the required coverage, and the graph files were later overwritten by tests that wrote to real paths.
  - `graph/nodes.yaml` was restored to the immutable harness nodes (one per convention file and per skill, including `promote`, with real edges).
  - `loop_thresholds.yaml` now lives only at the repository root; `skills/loop_thresholds.yaml` was removed. The config key is `agent_command` everywhere.
  - `checkpoint/step2..step4` were development milestones and were renamed to `checkpoint/dev-step2..dev-step4`. `checkpoint/bootstrap` pointed at a Step 5 commit before any AE8 bootstrap ran; it was deleted and will be recreated only after the real Phase 0 run.
  - Decisions D1-D4 are recorded in `docs/decisions.md` and are no longer open.
- Follow-up:
  - Run the real AE8-only bootstrap, merge, validate, then create `checkpoint/bootstrap`.

## [2026-12-04T12:00:00Z] bootstrap | LANLGeoMag AE8 pilot

- Phase: 1
- Target repository: `test_codebase_clones/LANLGeoMag`
- Target commit: `f9a6df2e`
- Content dump: `/tmp/opencode/AE8_dump.txt` (generated by `utils/qad_gitingest.py --content`, scoped by `graph/pilot_scope.yaml`)
- Included/excluded scope: `AE8/` only; 18 text files included, 5 binary/archive files skipped (`.zip`, `.exe`, binary content)
- `tree` dependency: installed at `/usr/bin/tree`; content mode is pure Python and does not need it
- Generated nodes: 17 (`layer: code`, `domain: target`)
- Kind distribution: `function: 10`, `function-declaration: 4`, `include: 2`, `subroutine: 1`
- Spot-check: 10 randomly selected function nodes checked against source lines; 0 false positives after the fix below
- Parser bug found and fixed: `//****` banner comments were treated as `/*` block-comment openers, hiding functions and producing `strcpy`/`printf` false positives. Fixed in `scripts/bootstrap_graph.py`; regression test `test_c_slash_star_banner_comment_is_not_a_block_comment`.
- Parser limitations: only `.c/.h/.cc/.cpp`, `.py`, `.f/.for/.f90`, `.md` are parsed; `.txt`, `README`, `.asc`, and `.dat` files are ignored; C macros are not expanded.
- Merge: dry-run reported `Added: 17`, then real merge wrote `graph/nodes.generated.yaml`; second dry-run reported `Added: 0`, `Unchanged: 17`
- Validation: `Validation PASSED: 26 nodes, no errors`
- Files changed:
  - `graph/nodes.generated.yaml` (gitignored)
  - `scripts/bootstrap_graph.py`
  - `tests/test_bootstrap_graph.py`
- Checkpoint tag: `checkpoint/bootstrap`
- Follow-up:
  - Phase 1 work may begin only after `agent_command` is set to a real launcher.

## [2026-12-04T11:06:18Z] incident | simulated failure halt

- Phase before/after: 3 -> 2
- Trigger: simulated_failure (test_failure_rate 100% >= 20%)
- Failed scope: loop
- Restored checkpoint: none
- Preserved state: none
- Affected paths: wiki/phase.yaml, wiki/log.md
- Follow-up: inspect the failing iteration; rerun after fixing.


## [2026-12-04T11:07:00Z] incident | demotion simulation state restored

- Phase before/after: 2 -> 1
- Trigger: acceptance test cleanup
- Failed scope: none
- Restored checkpoint: `checkpoint/bootstrap`
- Preserved state: simulated incident above retained for evidence
- Affected paths: `wiki/phase.yaml`
- Follow-up: none; Phase 1 remains the operating phase until a real gate is passed.

## [2026-12-04T11:20:00Z] incident | canonical graph location corrected

- Phase before/after: 1 -> 1
- Trigger: audit requirement that AE8 target nodes appear in `graph/nodes.yaml`
- Failed scope: none
- Restored checkpoint: `checkpoint/bootstrap`
- Preserved state: prior log entries retained
- Affected paths: `graph/nodes.yaml`, `scripts/merge_graph_nodes.py`, `tests/test_merge_graph_nodes.py`
- Correction:
  - `graph/nodes.yaml` is now the canonical merged graph (immutable harness nodes + current generated code/doc nodes). `graph/nodes.generated.yaml` is no longer read by default; staging files stay in `/tmp/opencode`.
  - The bootstrap merge above is re-applied to `graph/nodes.yaml`; counts are recorded in the final report.
- Follow-up: none.

## [2026-12-04T12:30:00Z] bootstrap | parser recall check (AE8)

- Phase: 1
- Scope: `graph/pilot_scope.yaml` -> `AE8/` only
- Independent method: documented column-0 grep heuristic (ctags is not installed); unique function/prototype symbols per file
- Function/prototype recall: 0 missing unique symbols across all 18 included files
- Macro recall: parser previously skipped `#define`; added `macro` nodes for object-like and function-like macros. 15 macros now captured (4 in `Lgm_AE8_AP8.c`, 7 in `Lgm_AE8_AP8.h`, 4 in `trmfun.c`), 0 missing
- struct/union/enum/typedef: 0 occurrences in the AE8 C/H files; parser support already covered by tests
- Zero-node files: `radbelt.for` is a legacy implicit main program with no `PROGRAM` statement (no named program unit); the other 10 zero-node files are data/prose (`.asc`, `.dat`, `README`, `input`, `mike`, `readme_eng.txt`) and are intentionally not parsed
- Skipped content: 5 files (`AE8_Fmt`, `radbelt`, `radbeltfor` binaries; `ap8ae8.html`, `readme_rus.txt` non-UTF-8) plus 2 extension-excluded (`ap8ae8.exe`, `ap8ae8.zip`)
- Result: 32 target nodes (`function: 10`, `function-declaration: 4`, `include: 2`, `macro: 15`, `subroutine: 1`); merge dry-run `Added: 15`, real merge, validate `41 nodes, no errors`
- Regression test: `test_c_define_macros_are_nodes`

## [2026-12-04T12:45:00Z] graph | generated edges and source provenance

- Phase: 1
- Generated edge file: `graph/edges.generated.yaml` (replaced on every merge; every edge has `generated: true`)
- Edge counts: `implements: 7`, `includes: 2` (total 9)
- `implements`: C-family definition -> matching C header declaration, by symbol name. Fortran `trmfun.for` definitions are intentionally not linked to C header declarations.
- `includes`: `AE8/Lgm_AE8_AP8.c -> AE8/Lgm_AE8_AP8.h` (resolved); `AE8/radbelt.c -> Lgm_AE8.h` (`resolved: false`; the quoted header does not exist in the target)
- Agent-authored `graph/edges.yaml` is byte-for-byte untouched (covered by test)
- Provenance added to `graph/pilot_scope.yaml`: `target_repo`, `target_commit: f9a6df2ebcf5704ed52ab3e9f43142e93975b87a`, `last_bootstrap: 2026-12-04`
- `scripts/validate_graph.py --check-sources`: verifies every target node's file exists and its symbol appears within +/-5 lines of the recorded line; doctored-node check fails as expected
- Real graph: `Validation PASSED: 41 nodes, no errors`; `Sources PASSED: 32 target node(s) verified`
- Tests: `test_generated_edges_are_idempotent_and_agent_edges_untouched`, `test_check_sources_passes_on_real_symbol`, `test_check_sources_flags_doctored_node`, `test_check_sources_flags_missing_file`

## [2026-12-04T13:00:00Z] tooling | reproducible target-graph regeneration

- Phase: 1
- Added `scripts/regen_target_graph.sh`: content dump -> bootstrap -> merge dry-run -> merge -> provenance -> `validate_graph.py --check-sources`
- Staging artifacts now live in the gitignored `.cache/` directory (`content_dump: .cache/AE8_dump.txt`, `staging_nodes: .cache/AE8_nodes.yaml`)
- Added `scripts/record_provenance.py` to refresh `target_commit` and `last_bootstrap` in `graph/pilot_scope.yaml`
- Removed external `gitingest` references; the local `utils/qad_gitingest.py --content` produces the dump
- Made committed test fixture paths repo-relative (removed machine-specific absolute paths)
- Idempotence: two consecutive runs report `Added: 0`, `Unchanged: 32`, and the second run leaves `git status --short` empty

## [2026-12-04T13:10:00Z] incident | generated-edge test isolation

- Phase before/after: 1 -> 1
- Trigger: Step 11 idempotence check found `graph/edges.generated.yaml` emptied by the test suite
- Failed scope: tests
- Restored checkpoint: `checkpoint/dev-step11`
- Preserved state: prior log entries retained
- Root cause: `merge_graph`'s `generated_edges_path` default was bound at definition time, so tests that omitted it wrote the real `graph/edges.generated.yaml` with `edges: []`
- Fix: resolve the default at call time and add an autouse fixture that points every test at `tmp_path/edges.generated.yaml`
- Affected paths: `scripts/merge_graph_nodes.py`, `tests/test_merge_graph_nodes.py`, `graph/edges.generated.yaml`
- Verification: tests leave the real edge file at 9 edges; regeneration restores/keeps 9 edges

## [2026-12-04T13:30:00Z] loop | iteration contract and task queue

- Phase: 1
- Added `prompts/iteration.md`: one-task, read-only Phase 1 prompt with required result JSON
- Added `tasks/queue.yaml` with schema comments and seeded `T001` (pending)
- `scripts/loop.py` now selects the first `pending` task, renders the prompt template, and marks the task `done`/`blocked` from the validated result JSON
- Added `scripts/validate_result.py` for the six required result keys; invalid or missing results fail closed
- `--dry-run` prints the rendered `T001` prompt and writes no files or git state
- Tests: `tests/test_loop.py` (+6), `tests/test_validate_result.py` (8)

## [2026-12-04T13:45:00Z] loop | iteration hardening

- Phase: 1
- `agent_command` accepts a YAML list (preferred) or a string; the loop normalizes to a token list and runs with `shell=False`
- Per-iteration wall-clock limit: `iteration_timeout_seconds` (default 1800); timeout exits 124 and fails closed
- Checkpoint allowlist: `wiki/`, `graph/`, `tasks/`, `prompts/`, plus the active task's `scope`
- Pre-run refusal: uncommitted changes outside the allowlist exit 3 and name each file (`git status --porcelain -uall`)
- Post-iteration guard: `git diff --name-only <pre-sha>` plus untracked files; any forbidden path halts and demotes one phase, logs the paths, and leaves the task pending
- Added `--repo-root` so the guards are testable in a temporary git repository
- Tests: +7 in `tests/test_loop.py`, including a fake agent that writes `src/evil.py` and proves the halt/demotion

## [2026-12-04T14:00:00Z] docs | first supervised run runbook

- Phase: 1
- Ran `opencode --help` and `opencode run --help` (v2.3.2); `--file` attaches the rendered prompt
- Added a commented proposed list launcher next to the active `agent_command: "stub"`; not enabled
- Added `docs/first_run.md`: preconditions, exact one-iteration command, post-run inspection checklist, and print-only rollback
- Linked the runbook from `README.md`

## [2026-12-04T14:15:00Z] report | Steps 9-15 readiness

- Phase: 1 (unchanged; no iteration started)
- Recall: 0 missing symbols across 7 symbol-bearing AE8 files; 15 `#define` macros now captured
- Generated edges: `implements: 7`, `includes: 2`; agent edges unchanged (4)
- Graph: 41 nodes (9 immutable + 32 target); `validate_graph.py --check-sources` passes
- Tests: 69 passing; regeneration is idempotent (two runs leave `git status --short` empty)
- Launcher remains the intentional stub; the proposed `opencode run --file` list is commented in `loop_thresholds.yaml`
- First-iteration runbook: `docs/first_run.md`

## [2026-12-04T15:00:00Z] loop | protected paths and read-only enforcement

- Phase: 1
- Added `protected_paths` to `loop_thresholds.yaml`: `test_codebase_clones/`, `src/`, `scripts/`, `conventions/core/`, `CLAUDE.md`, `loop_thresholds.yaml`
- Protected paths block every task regardless of `scope`; only an explicit task `allow_write` overrides them
- Read-only tasks may write only `wiki/`, `graph/`, and `tasks/queue.yaml`; their scope is read access only
- Writable tasks may write `wiki/`, `graph/`, `tasks/`, `prompts/`, and their scope
- One function (`path_write_allowed`) now drives pre-run dirty checks and post-iteration checks
- Renames are checked on both the source and destination path (`git status` and `git diff --no-renames`)
- Timeout now kills the whole process group (`start_new_session=True` + `os.killpg`), with a grandchild test
- Tests: table-driven policy test, rename-out-of-protected test, and an AE8 source-edit halt test

## [2026-12-04T15:30:00Z] tooling | --explain and macro node count

- Added `--explain` to `scripts/navigate_graph.py`: shows per-node cost breakdown
  (token cost, slope multiplier, confidence, intent penalty) and frontier nodes
  considered but excluded
- Ran `navigate --intent "AE8 flux TRARA1 TRARA2" --domain target --explain`:
  34 nodes selected, total cost 2219; macro nodes in selection: LGM_AE8_H,
  LGM_AP8MAX, LGM_AP8MIN, LGM_AE8MAX, LGM_AE8MIN, LGM_INTEGRAL_FLUX,
  LGM_DIFFERENTIAL_FLUX, AMAX1, AMIN1, TRUE, FALSE = 11 macros out of 15 total
- If macros crowd out functions, a `kind` weight can be added to
  `graph/config.yaml` (macro < function) rather than deleting the nodes
- Seeded `tasks/queue.yaml` with T002 (include-relationships observation),
  T003 (Fortran TRARA vs C declarations), T004 (radbelt.c description),
  each with `required_symbols` where applicable; T001 remains first
