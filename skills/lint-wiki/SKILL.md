# Skill: lint-wiki

## Purpose

Health-check the wiki and its relationship to ground truth.

This skill finds contradictions, stale claims, orphan pages, missing links,
broken graph references, unsupported promotions, and phase-safety risks. It
does not merely compare wiki pages to one another: material claims must be
re-verified against code, tests, or git history.

## Trigger

Run:

- every `lint_every_iterations` completed iterations;
- before a Phase 2 or Phase 3 promotion;
- after a rollback or unexpected test-failure spike;
- before an overnight/unattended run;
- when navigation encounters contradictory or missing rules;
- on explicit user request.

Read thresholds from:

```text
skills/lint-wiki/thresholds.yaml
```plaintext

## Inputs

Required:

- `wiki/index.md`
- `wiki/log.md`
- `wiki/pages/observations/`
- `wiki/pages/verified/`
- `graph/nodes.yaml`
- `graph/edges.yaml`
- `skills/lint-wiki/thresholds.yaml`

As needed:

- actual code under `src/`;
- tests and test results;
- `git log`, `git show`, `git blame`, and commit history;
- conventions and skills referenced by graph nodes;
- `scripts/check_wiki_schema.py` for front-matter validation.

## Hard Rules

1. A wiki page is not evidence. Re-verify material claims against code,
   tests, or git history.
2. Do not automatically rewrite disputed claims into agreement.
3. Record every detected contradiction and its resolution state.
4. Never declare a clean lint pass if required source paths are unavailable
   or expected verification checks could not run.
5. A lint pass may recommend phase promotion; it cannot bypass the
   requirements in `skills/promote/SKILL.md`.
6. If demotion thresholds are exceeded, invoke
   `skills/checkpoint/SKILL.md` before work continues.

## Checks

### A. Structural Checks

Check for:

- pages present in `wiki/pages/` but absent from `wiki/index.md`;
- index entries pointing to missing pages;
- graph nodes whose `file:` targets do not exist;
- orphan pages with no inbound links or index entry;
- duplicate pages covering the same topic;
- broken Markdown links;
- observation/verified pages with no source reference;
- graph edges whose source or target node is missing.

### B. Claim Quality Checks

Check for:

- claims without a type (`evidence`, `inference`, `decision`, etc.);
- claims without confidence or verification status;
- verified claims without ground-truth evidence;
- claims whose source is older than the configured staleness window;
- broad, ambiguous, or non-atomic assertions;
- user answers incorrectly represented as code-derived facts.

### C. Contradiction Checks

Compare relevant pages, conventions, graph edges, code, tests, and git history
for conflicts such as:

- inconsistent numerical/configuration values;
- claims that behavior exists when tests/code show otherwise;
- a convention that conflicts with current implementation;
- an observation contradicted by a newer commit;
- obsolete workarounds presented as current requirements.

### D. Ground-Truth Re-Verification

For every high-priority claim selected by thresholds:

1. identify its cited source;
2. re-read relevant code;
3. run targeted tests where practical;
4. inspect git history if behavior appears historical;
5. classify result as:

```text
confirmed
contradicted
inconclusive
stale
unverifiable
```plaintext

Do not use a different wiki page as the sole re-verification source.

### E. Phase Safety Checks

Evaluate configured phase gates:

- unresolved contradiction count;
- failed verification count;
- test failure rate over the recent iteration window;
- number of blocking `help-me` questions;
- stability of core conventions;
- coverage of touched domains by verified knowledge.

### F. Front-Matter Schema Validation

Validate that every page in `wiki/pages/observations/` conforms to the
front-matter schema defined in `wiki/SCHEMA.md`. Use:

```bash
python scripts/check_wiki_schema.py <wiki_root>
```

Record:

- pages with missing or invalid front matter;
- violations of required fields (`title`, `repeat_count`, `first_seen`,
  `last_seen`, `evidence`, `scope`, `status`);
- pages where `scope: behavioral` has `repeat_count < minimum_repeat_count`
  from `skills/promote/thresholds.yaml`;
- pages promoted to `verified` without `status: verified` and complete evidence.

Flag these as repair needed; do not auto-fix. Record the count of schema
defects in the lint log output.

## Procedure

### 1. Load Thresholds and Establish Scope

Read `thresholds.yaml`.

Determine:

- current phase from latest `phase` entry in `wiki/log.md`;
- iterations since last lint;
- domains touched since last lint;
- whether this is a scheduled, pre-promotion, post-incident, or manual lint.

### 2. Run Structural Checks

Record every defect with:

- severity;
- affected page/node/path;
- evidence;
- recommended repair action.

### 3. Prioritize Claims for Re-Verification

Prioritize:

1. claims proposed for promotion;
2. claims governing safety or behavior;
3. recently changed claims;
4. claims in contradictory clusters;
5. claims used by recent navigation decisions.

### 4. Re-Verify Against Ground Truth

Perform targeted checks. Record command/result or source location.

If verification cannot be performed, mark the claim `unverifiable`; do not
silently retain its verified status.

### 5. Apply Only Safe Repairs

The linter may:

- repair missing index entries;
- add missing source links;
- flag broken links;
- add contradiction edges;
- demote a `verified` claim back to `observation` when evidence no longer
  supports it.

The linter must not:

- delete historical claims merely because they are wrong;
- promote claims;
- erase contradiction records;
- modify source code solely to make the wiki appear correct.

### 6. Evaluate Demotion and Escalation

If configured demotion thresholds are breached:

1. halt the active autonomous loop;
2. invoke `skills/checkpoint/SKILL.md`;
3. roll back to the last known-good checkpoint when required;
4. downgrade the phase by one level;
5. append an incident entry to `wiki/log.md`;
6. require a fresh evidence window before re-promotion.

### 7. Run Front-Matter Schema Validation

Run `python scripts/check_wiki_schema.py <wiki_root>` and record:

- number of valid observation pages;
- number of pages with schema defects;
- list of specific defects by page name.

### 8. Log the Lint Result

Append:

```markdown
## [<ISO date>] lint | <scope>

- Phase evaluated: <1|2|3>
- Structural defects: <count>
- Claims re-verified: <count>
- Confirmed: <count>
- Contradicted: <count>
- Inconclusive/unverifiable: <count>
- Stale claims: <count>
- Schema defects: <count>
- Demotion triggered: yes | no
- Required follow-up:
  - <item>
```plaintext

## Output

A lint pass produces:

- corrected low-risk structural metadata where appropriate;
- a documented set of verified, contradicted, stale, and unresolved claims;
- graph contradiction edges where applicable;
- a logged phase-safety decision;
- either permission to continue, a request for `help-me`, or a rollback and
  phase-demoted recovery path.

Lint also produces a schema validation report listing all observation pages
that fail front-matter validation, with specific defect descriptions.
```

