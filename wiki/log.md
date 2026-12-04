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
   ```plaintext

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
   ```plaintext

6. Never claim a command, test, commit, tag, rollback, or promotion completed
   unless it was actually run and confirmed.
7. Use consistent headings so recent activity can be inspected with:

   ```bash
   grep "^## \[" wiki/log.md | tail -20
   ```plaintext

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
```plaintext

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
```plaintext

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
```plaintext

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
```plaintext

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
```plaintext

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
```plaintext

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
```plaintext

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

## Baseline

- CLAUDE.md: 2287 chars → 572 tokens
- conventions/core/invariants.md: 3954 chars → 989 tokens
- Combined: 6241 chars → 1560 tokens (chars/4)

