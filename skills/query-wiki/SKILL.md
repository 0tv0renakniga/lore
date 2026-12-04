# Skill: query-wiki

## Purpose

Answer a question using the project's persistent wiki while preserving source
traceability, uncertainty, and the distinction between verified knowledge and
unverified observations.

The wiki is a synthesized navigation layer, not the ultimate source of truth.
For important claims, cite the underlying code, tests, git history, user
decision, or original document recorded in the relevant wiki page.

## Trigger

Run when:

- a user asks a question about the codebase or accumulated project knowledge;
- an agent needs a synthesized answer before beginning a task;
- a task requires comparison between subsystems, decisions, or historical
  findings;
- the user asks for a report, table, explanation, or summary derived from
  the wiki.

## Inputs

Required:

- User or agent question
- `wiki/index.md`
- Relevant entries from `wiki/pages/`

Optional:

- `graph/nodes.yaml`
- `graph/edges.yaml`
- Relevant source files, tests, git history, or raw sources
- Current phase from `wiki/log.md`

## Hard Rules

1. Read `wiki/index.md` before loading individual wiki pages.
2. Load only pages relevant to the question; use
   `skills/navigate/SKILL.md` when the topic spans a substantial domain.
3. Distinguish `verified` claims from `observation` claims in the answer.
4. Do not present an observation or inference as a confirmed fact.
5. Do not rely exclusively on a wiki page when the question is high impact,
   implementation-changing, safety-related, or contradicted. Re-check the
   cited ground truth.
6. Cite the most direct available evidence: source path, test command/result,
   commit hash, user decision, or original document identifier.
7. If the wiki cannot answer the question adequately, say what is missing;
   do not fill gaps with plausible guesses.

## Procedure

### 1. Parse the Question

Determine:

- question type: factual, comparison, explanation, historical, design,
  status, or decision;
- affected domains, files, symbols, and task keywords;
- whether the question requires current verification or can be answered from
  existing documented knowledge;
- whether a resulting answer would be useful as a persistent wiki page.

### 2. Read the Index First

Read `wiki/index.md` and identify:

- candidate pages;
- page status: observation or verified;
- source count;
- last-updated date;
- related graph nodes and tags.

Do not read every wiki page.

### 3. Retrieve the Minimum Relevant Page Set

Load:

1. directly matching verified pages;
2. relevant observations only when clearly labeled as unverified;
3. pages linked by the selected pages when needed for synthesis;
4. graph metadata if the question concerns code-path relationships.

If the index has no relevant entry, inspect source code/tests as appropriate
and consider using `skills/ingest-source/SKILL.md` afterward.

### 4. Check for Conflicts and Freshness

Before answering, check whether selected pages include:

- contradiction markers;
- stale claims;
- unresolved `help-me` questions;
- references to missing sources;
- claims superseded by a newer page or git change.

For a material conflict:

- summarize competing evidence;
- state that the result is unresolved;
- recommend `skills/lint-wiki/SKILL.md` or `skills/help-me/SKILL.md` when
  necessary.

### 5. Verify When Necessary

Re-check code, tests, or git history when:

- the answer will guide an implementation change;
- a selected page is an observation;
- sources are stale;
- the answer concerns a safety, data, deployment, or core-convention issue;
- multiple pages disagree.

Record any new evidence through `skills/ingest-source/SKILL.md`.

### 6. Produce a Source-Aware Answer

Use this response structure when appropriate:

```markdown
## Answer

<Direct answer>

## Confidence and Evidence

- **Verified:** <claims supported by code/tests/git/user decision>
- **Observed / unverified:** <claims that remain tentative>
- **Unresolved:** <conflicts or gaps>

## Sources

- `<path or identifier>` — <what it supports>
- `<path or identifier>` — <what it supports>
```plaintext

Keep the answer proportional to the request. Do not add a long report when
the user asked a narrow factual question.

### 7. File Durable Discoveries

If the query produces a durable artifact, such as a comparison, architecture
summary, or resolved connection between topics:

1. create or update an appropriate page under `wiki/pages/observations/`;
2. label it with its evidence and verification state;
3. update `wiki/index.md`;
4. append a `query` entry to `wiki/log.md`.

Do not file trivial chat responses that add no reusable knowledge.

## Output

A successful query produces:

- a direct answer;
- a clear confidence distinction;
- traceable source references;
- an explicit unresolved-items list when applicable;
- optional durable wiki updates for significant synthesized findings.

## Failure Handling

| Condition | Action |
|---|---|
| No matching wiki content | State the gap; inspect ground truth if task requires it |
| Relevant pages contradict each other | Do not choose silently; invoke lint or help-me |
| Page is stale | Re-verify before making a strong claim |
| Source path is missing | Flag it in `wiki/log.md`; do not fabricate evidence |
| Query exceeds context budget | Use index summaries, prioritize verified pages, and state scope limitations |
```plaintext

---

## 2. `skills/promote/SKILL.md`

```markdown
# Skill: promote

## Purpose

Promote repeated, ground-truth-verified knowledge from the high-churn wiki
observation layer into the stable verified and behavioral layers.

Promotion is the boundary between:

- **RAM:** `wiki/pages/observations/` — provisional, high-churn findings;
- **verified knowledge:** `wiki/pages/verified/` — evidence-backed claims;
- **firmware:** `conventions/`, graph metadata, and reusable skills —
  stable behavioral guidance.

This skill runs more slowly than task execution. It must not promote every
new observation or rewrite conventions after every iteration.

## Trigger

Run when one or more conditions is met:

- every `promotion_every_iterations` completed iterations;
- an observation has appeared independently at least `minimum_repeat_count`
  times;
- a user requests a promotion review;
- a Phase 2 or Phase 3 gate requires updated verified coverage;
- a stable repeated pattern is blocking future tasks;
- an explicit checkpoint is requested.

Read tunable values from:

```text
skills/promote/thresholds.yaml
```plaintext

## Inputs

Required:

- `wiki/pages/observations/`
- `wiki/pages/verified/`
- `wiki/index.md`
- `wiki/log.md`
- `graph/nodes.yaml`
- `graph/edges.yaml`
- `skills/promote/thresholds.yaml`

As needed:

- source code;
- test commands and results;
- git history;
- user decisions recorded through `help-me`;
- existing conventions and skills.

## Hard Rules

1. Promotion requires re-verification against ground truth: code, tests,
   git history, or explicitly recorded user/team decisions.
2. Another wiki page is not sufficient re-verification evidence.
3. A pattern must meet the configured repeat threshold unless the user
   explicitly identifies it as a hard invariant or decision.
4. Promotion is additive and conservative. Prefer updating an existing
   convention over creating redundant rule files.
5. Do not convert uncertain architectural guesses into behavioral rules.
6. Do not edit auto-generated `layer: code` or `layer: doc` nodes in
   `graph/nodes.yaml`; regenerate those through bootstrap when needed.
7. Every successful promotion must be committed and tagged through
   `skills/checkpoint/SKILL.md`.
8. If re-verification fails, do not promote. Preserve the failed claim and
   record the contradiction or uncertainty.

## Promotion Eligibility

An observation is eligible when all applicable conditions hold:

- it has a stable topic and source references;
- it has been observed independently at least `minimum_repeat_count` times;
- it has no unresolved high-severity contradiction;
- its re-verification evidence is current;
- it is relevant beyond one isolated task;
- it can be stated as a clear, actionable, scoped claim.

Examples of promotable patterns:

- a repeated test setup requirement;
- a confirmed error-handling convention;
- a stable module ownership boundary;
- a user-confirmed business constraint;
- a reusable task procedure.

Examples that should remain observations:

- a single failing test;
- a speculative explanation;
- a historical workaround with unclear current relevance;
- one-off implementation details;
- unresolved design alternatives.

## Procedure

### 1. Load Thresholds and Identify Candidates

Read `skills/promote/thresholds.yaml`.

Review observation pages and identify candidates based on:

- repeat count;
- recency;
- use in recent tasks;
- explicit promotion-candidate marker;
- relevance to phase readiness;
- scope beyond a single file or temporary incident.

### 2. Re-Verify Against Ground Truth

For each candidate:

1. locate all source references;
2. re-read relevant code;
3. run targeted tests where applicable;
4. inspect git history if the claim is historical;
5. review explicit user decisions if organizational intent is involved;
6. classify the result:

```text
confirmed
contradicted
inconclusive
stale
unverifiable
```plaintext

Record exact evidence, including paths, commands, result summaries, or commit
hashes.

### 3. Handle Failed Verification

If verification is `contradicted`, `inconclusive`, `stale`, or
`unverifiable`:

- keep the original observation;
- update its verification status;
- add a contradiction or uncertainty note;
- add a `contradicts` edge to `graph/edges.yaml` when applicable;
- invoke `skills/help-me/SKILL.md` if code/tests/git cannot resolve material
  business or historical ambiguity;
- do not promote it.

### 4. Move Confirmed Knowledge to `verified/`

For confirmed candidates:

1. create or update a page in:

   ```text
   wiki/pages/verified/
   ```plaintext

2. retain source references and verification date;
3. mark the source observation as:
   - promoted;
   - superseded by the verified page; or
   - retained as historical context;
4. update links in `wiki/index.md`.

Use this structure:

```markdown
# <Topic>

## Status

- State: verified
- Confidence: high
- Last confirmed: <ISO date>
- Verification basis: code | tests | git | user decision
- Related graph nodes: `<node-id>`

## Verified Claims

### <Claim>

- Claim: <clear scoped statement>
- Evidence:
  - `<source path, command, commit, or decision>`
- Scope: <where it applies>
- Exceptions: <known exceptions>
- Last verified: <ISO date>

## Related Pages

- [[wiki/pages/observations/<source-page>]]
```plaintext

### 5. Distill Behavioral Knowledge Carefully

Only create or update `conventions/` or `skills/` when the verified knowledge
answers one of these questions:

- How should the agent behave in this project?
- What restriction or workflow must apply repeatedly?
- What reusable procedure improves safe execution?
- What domain-specific convention prevents recurring errors?

When distilling:

- write concise rules, not long historical narratives;
- include scope and exceptions;
- link back to the verified wiki page;
- avoid duplicating core invariants;
- create a separate domain convention only if the rule is sufficiently
  specific and likely to recur.

### 6. Update Graph Metadata

For a new or materially changed convention/skill:

1. add or update its agent-authored node in `graph/nodes.yaml`;
2. set:
   - `layer`;
   - `kind`;
   - `file`;
   - `token_cost`;
   - `summary`;
   - `triggers`;
   - `slope_from_root`;
   - `verified: true`;
   - `last_confirmed`;
3. add cross-node relationships to `graph/edges.yaml` when required;
4. do not alter generated code/doc nodes by hand.

### 7. Update Index and Log

Update `wiki/index.md` for new verified pages.

Append to `wiki/log.md`:

```markdown
## [<ISO date>] promote | <topic>

- Candidate observation: <path>
- Repeat count: <count>
- Verification result: confirmed | contradicted | inconclusive | stale
- Ground-truth evidence:
  - <path, test command/result, commit, or user decision>
- Verified page: <path or none>
- Convention/skill changes: <paths or none>
- Graph changes: <node/edge identifiers or none>
- Checkpoint tag: <tag>
```plaintext

### 8. Checkpoint

For successful behavioral promotion:

1. run relevant tests;
2. invoke `skills/checkpoint/SKILL.md`;
3. use a tag matching:

```text
checkpoint/promote-<YYYYMMDD-HHMM>
```plaintext

Do not continue autonomous work until the checkpoint is confirmed.

## Output

A successful promotion produces:

- a re-verified page under `wiki/pages/verified/`;
- source-linked updates to `wiki/index.md`;
- optional concise updates to `conventions/` or reusable skills;
- updated graph metadata;
- a promotion log entry;
- a commit and named checkpoint tag.

## Failure Handling

| Condition | Action |
|---|---|
| Candidate lacks repeat evidence | Keep as observation |
| Ground truth contradicts candidate | Flag contradiction; do not promote |
| Tests cannot run | Mark verification incomplete; do not promote behavior rule |
| Business intent cannot be derived from repo | Invoke `help-me` |
| Promotion changes core convention | Require clean lint and checkpoint before phase advancement |
| Promotion causes test/lint regression | Roll back via checkpoint skill and downgrade phase if threshold requires it |
```plaintext

---

## 3. `skills/promote/thresholds.yaml`

```yaml
# skills/promote/thresholds.yaml
#
# Conservative pilot defaults for the wiki -> verified -> convention promotion
# pipeline. Calibrate only after controlled pilot runs, and record the reason
# for every threshold change in wiki/log.md.

promotion_schedule:
  # Run a scheduled promotion review after this many completed iterations.
  promotion_every_iterations: 5

  # Permit explicit user-requested promotion reviews between scheduled runs.
  allow_manual_promotion: true

  # Promotion is required before attempting a Phase 3 readiness review if
  # there are qualifying candidates.
  review_before_phase_3: true

eligibility:
  # A claim must be independently observed this many times before routine
  # promotion. Explicit user/team decisions may bypass this threshold but
  # still require a durable source record.
  minimum_repeat_count: 3

  # A candidate should have evidence from at least this many distinct source
  # events, such as separate iterations, tests, commits, or user answers.
  minimum_distinct_source_events: 2

  # A candidate older than this many days must be re-verified before it can
  # be promoted, even if it was previously checked.
  verification_freshness_days: 14

  # One unresolved high-severity contradiction blocks promotion.
  max_unresolved_high_severity_contradictions: 0

verification:
  # At least one ground-truth category is required. Valid categories:
  # code, test, git, user-decision.
  require_at_least_one_ground_truth_source: true

  # Behavioral rules must have stronger evidence than informational verified
  # pages: require code/test evidence unless the rule is an explicit,
  # documented user/team decision.
  behavioral_rule_requires_code_or_test: true

  # Run targeted tests before a promotion that changes conventions or skills,
  # when relevant tests exist.
  run_targeted_tests_for_behavioral_changes: true

  # Treat unrun/failed required tests as a promotion blocker.
  block_promotion_on_required_test_failure: true

distillation:
  # Prevent a single promotion run from making broad, destabilizing changes.
  max_convention_files_changed_per_promotion: 3
  max_new_graph_nodes_per_promotion: 5

  # Avoid creating a domain convention unless it is expected to recur.
  require_reusable_scope_for_new_domain_convention: true

  # Core invariants should almost never change.
  require_explicit_user_approval_for_core_invariant_change: true

phase_readiness:
  # Verified pages added or confirmed in this many recent iterations may
  # count toward Phase 2/3 coverage gates.
  recent_iteration_window: 10

  # A promotion checkpoint must pass a clean lint before it can support
  # a Phase 3 transition.
  require_clean_lint_after_behavioral_promotion_for_phase_3: true

checkpointing:
  # Create a named git checkpoint after every successful promotion.
  required: true

  # Format is interpreted by skills/checkpoint/SKILL.md.
  tag_prefix: "checkpoint/promote-"

failure_response:
  # Failed verification does not delete the original observation.
  preserve_failed_candidates: true

  # If a promotion causes required tests to fail, halt and roll back rather
  # than attempting repeated autonomous repair against a moving rule set.
  rollback_on_post_promotion_required_test_failure: true
