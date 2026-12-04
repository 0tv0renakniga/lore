# Skill: help-me

## Purpose

Convert important unresolved ambiguity into concise, high-leverage questions
that a human can answer, research, or decide.

Use this skill when code, tests, wiki pages, graph metadata, and git history
cannot reliably establish the correct implementation direction. It is a
grounding mechanism, not a generic request for the human to do the agent's
work.

## Trigger

Invoke when one or more of these conditions applies:

- two or more technically valid designs have materially different outcomes;
- business, compliance, organizational, user, or historical intent is needed;
- a legacy workaround cannot be explained from code, tests, or git history;
- proceeding requires guessing about a high-impact behavior;
- a wiki contradiction cannot be resolved against ground truth;
- a task is blocked by an external fact unavailable in the repository.

Do **not** invoke merely because more code could be read, a test has not been
run, or a standard debugging step has not been attempted.

## Inputs

Required:

- Current phase from the latest `phase` entry in `wiki/log.md`
- Task and completion condition
- Specific ambiguity
- Evidence already checked
- Consequence of choosing the wrong answer

Optional:

- Relevant source paths, commits, test failures, wiki pages, and graph nodes
- Candidate options with tradeoffs
- Recommended research location or stakeholder role

## Phase Behavior

| Phase | Behavior |
|---|---|
| Phase 1 — Cold Start | Blocking. Ask the user and wait before proceeding on the ambiguity. |
| Phase 2 — Momentum Building | Async by default. Add question to `wiki/questions.md`; continue only unblocked work. |
| Phase 3 — Autonomous | Async. Queue question and continue only when no risk of corrupting source, conventions, or checkpoints. |
| Any phase, hard-blocking ambiguity | Halt and ask synchronously. |

A hard-blocking ambiguity is one where a wrong choice could cause irreversible
data loss, security/privacy exposure, a false convention promotion, source
corruption, or substantial rework.

## Hard Rules

1. Ask no more than **three** questions for a single ambiguity.
2. Ask questions a human can realistically answer or research.
3. State what was already checked so the user does not repeat agent work.
4. Offer bounded options when possible; do not force the user to infer the
   implementation space from scratch.
5. Do not silently guess after deciding an ambiguity warrants `help-me`.
6. Treat user answers as `decision` or `user-answer` sources, not as
   code-derived evidence.
7. In Phase 2/3, do not continue work that depends on an unanswered
   hard-blocking question.
8. When an answer arrives, ingest it through `skills/ingest-source/SKILL.md`.

## Procedure

### 1. Exhaust Repository-Local Evidence

Before asking, check the minimum relevant set of:

- source code and comments;
- targeted tests and test output;
- existing verified wiki pages;
- relevant observations;
- git history, blame, and commits;
- conventions and graph edges.

Record what was checked.

### 2. Classify the Missing Information

Choose one category:

```text
historical-context
business-rule
organizational-intent
external-constraint
design-choice
user-experience
compliance-or-policy
priority-or-scope
```plaintext

### 3. Determine Whether It Blocks

Ask:

- Can an implementation proceed safely without this answer?
- Would the answer change APIs, persistent data, user-visible behavior,
  security, tests, or convention promotion?
- Is there meaningful unblocked work available?

If yes to the second question, treat it as blocking unless the task can be
cleanly partitioned.

### 4. Formulate the Question

Use this format:

```markdown
### Question: <short title>

- **Status:** open | blocking
- **Category:** <category>
- **Task:** <task summary>
- **Why it matters:** <specific consequence>
- **What I checked:**
  - `<path/test/commit/wiki page>` — <result>
- **Options, if known:**
  1. `<option A>` — <consequence>
  2. `<option B>` — <consequence>
- **Question for you:** <one direct researchable question>
- **Needed by:** <task/iteration or phase>
```plaintext

Avoid vague prompts such as “What should this do?”

### 5. Act According to Phase

#### Phase 1

Present the question to the user and stop work on the dependent task.

Log:

```markdown
## [<ISO date>] help-me | blocking <title>

- Phase: 1
- Task: <task>
- Question ID: `<id>`
- Status: awaiting answer
```plaintext

#### Phase 2 or Phase 3

Add the question to `wiki/questions.md`.

Then:

- continue independent work;
- mark dependent work as blocked;
- avoid promoting any claim contingent on the unanswered question;
- periodically check whether an answer has been provided.

### 6. Ingest the Answer

When answered:

1. mark the question `answered` in `wiki/questions.md`;
2. invoke `skills/ingest-source/SKILL.md`;
3. record whether the answer is:
   - a decision;
   - historical context;
   - a constraint;
   - new evidence requiring verification;
4. re-run navigation if the answer changes task scope;
5. resume blocked work only after the answer is recorded.

## Output

A successful use of this skill produces:

- a concise, answerable question;
- a clear blocking/non-blocking decision;
- a durable record in `wiki/questions.md` and `wiki/log.md`;
- a source-ingested answer when available;
- no fabricated resolution.
