# Skill: checkpoint

## Purpose

Create recoverable git checkpoints around meaningful agent state transitions,
and safely recover from bad iterations, failed promotions, or autonomous-run
drift.

Git commits preserve history. Named tags provide stable, human-readable
recovery points.

## Trigger

Run:

- at the end of every completed `until-done` iteration;
- after graph bootstrap or re-seed;
- after a successful promotion;
- after a phase transition;
- after a clean lint pass, when relevant;
- immediately when rollback thresholds are breached.

## Hard Rules

1. Never claim a commit, tag, reset, or rollback occurred unless the command
   was executed successfully and its result was confirmed.
2. Do not checkpoint known broken or incomplete work as a “known-good” tag.
   Log it as an incident or work-in-progress commit instead.
3. Do not delete bad commits during rollback. Move the current branch/HEAD
   pointer while preserving recoverability through git history and reflog.
4. Confirm the repository and branch before destructive commands.
5. Use `git status` before committing and after rollback.
6. Never run `git reset --hard` while uncommitted work must be preserved.
   Stash, commit, or stop for human guidance first.

## Tag Convention

| Event | Tag format |
|---|---|
| Bootstrap | `checkpoint/bootstrap` |
| Iteration completion | `checkpoint/iter-<n>` |
| Promotion | `checkpoint/promote-<YYYYMMDD-HHMM>` |
| Phase transition | `checkpoint/phase-<n>-<YYYYMMDD-HHMM>` |
| Clean lint | `checkpoint/lint-clean-<YYYYMMDD-HHMM>` |
| Development milestone | `checkpoint/dev-step-<n>` |

Use a timezone-consistent timestamp. Do not reuse a tag name.

### Dev tags vs loop tags

`checkpoint/iter-<n>`, `checkpoint/promote-*`, and `checkpoint/phase-*` are
**loop tags**: `scripts/loop.py` creates them automatically around real agent
iterations. `checkpoint/dev-step-<n>` tags are **development milestones**
created by a human or coding agent while building the harness itself. They are
not evidence that a loop iteration ran. Keep the two classes distinct.

## Create a Checkpoint

### 1. Preflight

Run:

```bash
git status
git branch --show-current
git log -1 --oneline
```
Confirm:

- repository is correct;
- expected changes are present;
- required tests/checks for the event have passed;
- there are no unrelated sensitive or generated files staged accidentally.

### 2. Commit

```bash
git add -A
git commit -m "<event-type>: <short accurate description>"
```
Examples:

```text
chore: bootstrap graph seed
iteration: repair checkout validation failure
promote: verify retry behavior convention
phase: transition to phase 2
```
### 3. Tag

```bash
git tag -a checkpoint/<event>-<identifier> -m "<description>"
git show --no-patch checkpoint/<event>-<identifier>
```
Record the confirmed tag in `wiki/log.md`.

## Rollback Procedure

### 1. Halt the Active Loop

Stop additional edits, promotions, and autonomous iterations.

### 2. Identify the Failure Scope

Determine whether the problem is:

- one failed iteration;
- a bad promotion;
- a phase-level/autonomous cascade;
- an uncertain state requiring human review.

List recent checkpoints:

```bash
git tag --list "checkpoint/*" --sort=-creatordate
```
Inspect a candidate checkpoint:

```bash
git show --no-patch <tag>
git diff <tag>..HEAD --stat
```
### 3. Preserve Current State

Before destructive reset:

```bash
git status
git diff > .cache/switchback-pre-rollback.diff
```
If there are uncommitted changes that must remain available:

```bash
git stash push -u -m "pre-rollback <incident-id>"
```
### 4. Reset to Last Known-Good Tag

`scripts/loop.py` only *prints* this command; it never executes it. A human or
this skill performs the reset after inspecting the incident.

Only after confirming the intended tag:

```bash
git reset --hard <checkpoint-tag>
git status
git log -1 --oneline
```
Do not force-push shared branches without explicit human authorization.

### 5. Recover System State

After rollback:

1. append an `incident` entry to `wiki/log.md`;
2. identify affected wiki pages, conventions, graph nodes, and skills;
3. downgrade the operating phase by one level if required by lint/promote
   thresholds;
4. run `skills/lint-wiki/SKILL.md`;
5. do not automatically resume an overnight loop after a rollback.

## Incident Log Format

```markdown
## [<ISO date>] incident | <short title>

- Trigger: <test spike | contradiction spike | failed promotion | manual>
- Failed scope: <iteration | promotion | phase>
- Restored checkpoint: `<tag>`
- Preserved state: <stash/diff path or none>
- Phase before/after: <n> -> <n>
- Affected paths/pages: <list>
- Follow-up:
  - <lint, help-me, manual review, new task>
```
## Output

A successful checkpoint operation produces:

- a confirmed commit;
- a confirmed annotated tag;
- a log entry with the tag and event scope.

A successful rollback produces:

- confirmed restoration to a named tag;
- preserved evidence of the failed state;
- an incident record;
- phase demotion when required;
- a lint-based recovery plan.
