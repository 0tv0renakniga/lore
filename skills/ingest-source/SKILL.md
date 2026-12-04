# Skill: ingest-source

## Purpose

Incorporate a new source, task result, test finding, user answer, or codebase
observation into the persistent wiki without prematurely treating it as truth.

The wiki is a compounding knowledge artifact. This skill writes new knowledge
first to `wiki/pages/observations/`; promotion to `wiki/pages/verified/` or
`conventions/` is handled only by `skills/promote/SKILL.md`.

## Trigger

Run when any of the following becomes available:

- a new document, article, issue, design note, or transcript;
- a user answer to a `help-me` question;
- a completed task result or relevant test output;
- a meaningful codebase discovery;
- a new pilot repository or subsystem;
- a post-rollback incident finding.

## Inputs

Required:

- Source material or observation
- Source identifier: path, URL, commit hash, test command, user response,
  issue number, or task ID
- Date/time of ingestion
- Current task/iteration, if applicable

Optional:

- Existing relevant wiki pages
- Relevant graph node IDs
- Confidence level
- Contradicting evidence

## Hard Rules

1. Raw sources remain immutable. Do not modify original documents, code,
   test output, or user-provided material.
2. Never convert an inference into a verified claim during ingestion.
3. Distinguish clearly between:
   - direct evidence;
   - inference;
   - open question;
   - contradiction;
   - user-provided organizational intent.
4. Do not duplicate an existing wiki page when an update to that page is
   more appropriate.
5. All factual claims must retain a source reference sufficient for later
   re-verification.
6. If a source contradicts a wiki claim, preserve both claims and flag the
   conflict. Do not silently overwrite history.

## Procedure

### 1. Classify the Source

Assign one source type:

| Source type | Examples |
|---|---|
| `code` | implementation, configuration, comments |
| `test` | test output, coverage result, failure trace |
| `git` | commit, blame, issue-linked historical change |
| `document` | README, architecture note, external article |
| `user-answer` | answer returned through `help-me` |
| `task-result` | completed loop finding or implementation result |
| `incident` | rollback, unexpected failure, drift event |

### 2. Identify Existing Context

Use `skills/navigate/SKILL.md` if the source concerns a non-trivial domain.

Read:

- `wiki/index.md`;
- only relevant existing wiki pages;
- relevant graph metadata;
- source code/tests when needed to avoid mislabeling direct evidence.

### 3. Extract Atomic Claims

Break the source into small, independently verifiable claims.

For each claim, label it as one of:

```text
evidence       -- directly stated or directly observable
inference      -- reasonable interpretation, not yet confirmed
decision       -- explicit user/team direction
question       -- unresolved uncertainty
contradiction  -- conflicts with an existing claim
```plaintext

Do not write broad summaries that obscure uncertainty.

### 4. Write or Update an Observation Page

Create or update a focused Markdown page in:

```text
wiki/pages/observations/
```plaintext

Use a stable descriptive filename:

```text
<domain>-<topic>.md
```plaintext

Example:

```text
wiki/pages/observations/checkout-retry-behavior.md
```plaintext

Use this page structure:

```markdown
# <Topic>

## Status

- State: observation
- Confidence: low | medium | high
- Last updated: <ISO date>
- Related graph nodes: `<node-id>`, `<node-id>`

## Claims

### <Claim title>

- Type: evidence | inference | decision | question | contradiction
- Claim: <atomic statement>
- Evidence: <source identifier and concise supporting detail>
- Verification status: unverified
- Notes: <scope, caveat, or next verification action>

## Related Pages

- [[relative-or-wiki-link]]

## Open Questions

- <question, if applicable>
```plaintext

### 5. Handle Contradictions Explicitly

When a new claim conflicts with an existing one:

1. retain the existing claim;
2. add a `contradiction` claim to the observation page;
3. add a `contradicts` relationship in `graph/edges.yaml` when both claims
   have graph-addressable nodes;
4. queue ground-truth verification through `skills/lint-wiki/SKILL.md`;
5. invoke `skills/help-me/SKILL.md` if code/tests/git history cannot resolve
   the contradiction.

### 6. Update the Wiki Index

Add or update the page entry in `wiki/index.md` with:

- page link;
- one-line summary;
- status (`observation` or `verified`);
- source count;
- last-updated date;
- relevant domain/tags.

### 7. Append an Audit Log Entry

Append an entry to `wiki/log.md` using the log format defined there.

At minimum include:

```markdown
## [<ISO date>] ingest | <short source title>

- Source type: <type>
- Source: <identifier>
- Pages created/updated: <paths>
- Claims added: <count>
- Contradictions flagged: <count>
- Follow-up: <lint, help-me, promotion candidate, or none>
```plaintext

### 8. Decide the Next Action

| Condition | Next action |
|---|---|
| Direct evidence only; no conflict | Keep as observation |
| Repeated pattern nearing promotion threshold | Mark as promotion candidate |
| Contradiction exists | Run or schedule lint |
| Missing business/historical intent | Invoke `help-me` |
| Source answers an open question | Update `wiki/questions.md` and linked observation |
| Source changes task direction | Re-run navigation before continuing |

## Output

A successful ingestion produces:

- one or more updated observation pages;
- an updated `wiki/index.md`;
- an append-only `wiki/log.md` entry;
- explicit references to sources, uncertainty, and contradictions;
- no unsupported promotion to verified knowledge.
