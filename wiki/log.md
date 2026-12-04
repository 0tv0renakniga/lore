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
```plaintext

---

## Events

<!-- Append all real events below this line. -->
```plaintext

---

## 3. `wiki/questions.md`

```markdown
# Open Questions

This file is the persistent queue for `skills/help-me/SKILL.md`.

It records ambiguities that cannot be reliably resolved from code, tests, wiki
pages, graph metadata, or git history alone. Questions should be concise,
researchable, and specific about why the answer matters.

Do not use this file as a generic to-do list. It is for missing context,
organizational intent, business rules, historical rationale, or external
constraints.

---

## Queue Rules

1. Every question receives a stable ID:

   ```text
   Q-<YYYYMMDD>-<short-id>
   ```plaintext

   Example:

   ```text
   Q-20261204-checkout-retry-limit
   ```plaintext

2. Phase behavior:
   - **Phase 1:** material ambiguities are blocking; ask synchronously.
   - **Phase 2:** queue questions and continue only independent work.
   - **Phase 3:** queue questions asynchronously; halt only for genuine
     hard-blocking ambiguity.
3. Ask no more than three questions for one ambiguity.
4. State what the agent already checked before requesting human input.
5. Do not delete answered questions. Move them to **Answered** and link the
   source-ingested result.
6. Questions resolved by code, tests, or git history move to
   **Superseded / Closed** with their grounding evidence.

---

## Blocking

Questions that halt dependent work. In Phase 1, all material `help-me`
questions generally begin here.

_No blocking questions yet._

---

## Open / Async

Questions raised in Phase 2 or Phase 3 where independent work may continue.

_No asynchronous questions yet._

---

## Answered

Questions answered by a user, stakeholder, or externally researched source.
The answer must be processed through `skills/ingest-source/SKILL.md`.

_No answered questions yet._

---

## Superseded / Closed

Questions resolved without a human answer, no longer relevant because scope
changed, or replaced by a more precise question.

_No closed questions yet._

---

## Question Template

Copy this template into the appropriate section.

```markdown
### Q-<YYYYMMDD>-<short-id>: <title>

- Status: open | blocking | answered | superseded | closed
- Phase raised: <1|2|3>
- Category: historical-context | business-rule | organizational-intent |
  external-constraint | design-choice | user-experience |
  compliance-or-policy | priority-or-scope
- Raised: <ISO-8601 timestamp>
- Task: <task ID or concise summary>
- Why it matters: <specific consequence of choosing incorrectly>
- What was checked:
  - `<path, test command, commit, wiki page>` — <result>
- Options:
  1. `<option A>` — <effect>
  2. `<option B>` — <effect>
- Question: <one direct human-answerable question>
- Blocks: <dependent task, file, or none>
- Owner / recommended source: <person role, document, or research location>
- Answer: <blank until answered>
- Answered: <timestamp or blank>
- Ingested to: <wiki page and/or log event, or blank>
```plaintext

---

## Example

```markdown
### Q-20261204-retry-limit: Why is checkout retry behavior capped at three attempts?

- Status: open
- Phase raised: 2
- Category: historical-context
- Raised: 2026-12-04T01:24:00-08:00
- Task: Clarify payment retry behavior before creating a domain convention.
- Why it matters: Raising or removing the limit could alter duplicate-charge
  risk and customer-facing recovery behavior.
- What was checked:
  - `src/checkout.py` — retry limit is set to `3`.
  - `tests/test_checkout.py` — tests cover failure but do not explain limit.
  - `git log -- src/checkout.py` — no explanatory commit found yet.
- Options:
  1. Preserve the limit of three — maintains current behavior.
  2. Make the limit configurable — increases flexibility but may change risk.
- Question: Is the three-attempt limit a business/payment-provider constraint,
  or a historical implementation choice?
- Blocks: Promotion of a checkout retry convention.
- Owner / recommended source: Payment-system maintainer or prior architecture decision.
- Answer:
- Answered:
- Ingested to:
```plaintext
