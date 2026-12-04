# Observation front-matter schema

Every page in `wiki/pages/observations/` must begin with this YAML front matter:

```yaml
---
title: "<observation title>"
repeat_count: <integer >= 0>
first_seen: "<ISO-8601 timestamp>"    # when first logged
last_seen: "<ISO-8601 timestamp>"      # last updated
evidence: ["<file:line>" | "<commit SHA>"]  # ground-truth support
contradicted_by: "<file:line | commit>"  # optional, empty if not contradicted
scope: "behavioral" | "descriptive"     # behavioral = code-observable
status: "observed" | "candidate" | "verified" | "contradicted"
---
```

## Field definitions

| Field | Required? | Description |
|---|---|---|
| `title` | yes | Short, searchable title for the observation |
| `repeat_count` | yes | Number of independent code locations supporting this claim |
| `first_seen` | yes | ISO-8601 timestamp (e.g. `2026-12-04T10:00:00+00:00`) |
| `last_seen` | yes | ISO-8601 timestamp, updated on each revision |
| `evidence` | yes | `file:line` or full `<commit SHA>` supporting the claim |
| `contradicted_by` | no | If the claim has been refuted, the evidence refuting it |
| `scope` | yes | `behavioral` = observed in code execution; `descriptive` = design/architecture claim |
| `status` | yes | `observed` (initial), `candidate` (awaiting promotion), `verified` (promoted to conventions/), `contradicted` (refuted) |

## Validation rules (used by `lint-wiki`)

- `repeat_count` must be an integer >= 0
- `first_seen` and `last_seen` must be valid ISO-8601 timestamps
- `evidence` must be a non-empty list of strings, each either `file:line` or a commit SHA
- `scope` must be either `behavioral` or `descriptive`
- `status` must be one of `observed`, `candidate`, `verified`, `contradicted`
- If `scope: behavioral`, then `repeat_count` should be >= `minimum_repeat_count` from
  `skills/promote/thresholds.yaml`

## Migration notes

- Existing observation pages without front matter should be treated as `status: observed`
  with `repeat_count: 0` until they are annotated or promoted.
- Pages promoted to `wiki/pages/verified/` must have `status: verified` and a
  complete evidence chain.
- The `contradicted_by` field is empty string `""` when no contradiction exists,
  not omitted entirely.
```

