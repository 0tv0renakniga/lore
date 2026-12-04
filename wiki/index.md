# Wiki Index

This is the content-oriented catalog for the `lore` wiki.

Read this file before loading individual wiki pages. It provides lightweight
routing metadata so agents can locate relevant knowledge without preloading the
entire wiki.

A page listed as **verified** has been re-checked against ground truth under
`skills/promote/SKILL.md`. A page listed as an **observation** is useful but
must not be treated as confirmed fact without checking its cited evidence.

---

## How to Use This Index

1. Identify task keywords, paths, symbols, domains, or question type.
2. Search this index for matching entries.
3. Load only the smallest relevant set of pages.
4. Prefer verified pages over observations when both are relevant.
5. Check linked sources, contradictions, and freshness before making a
   high-impact implementation or promotion decision.
6. Use `skills/query-wiki/SKILL.md` for questions and
   `skills/navigate/SKILL.md` for task-oriented routing.

---

## Core Project Knowledge

| Page | State | Summary | Sources | Last updated | Related graph nodes |
|---|---|---|---:|---|---|
| _No pages yet_ | — | Core project knowledge will be added during bootstrap and ingestion. | — | — | — |

---

## Verified Knowledge

Verified pages are evidence-backed and maintained by
`skills/promote/SKILL.md`.

### By Domain

| Domain | Page | Summary | Sources | Last verified | Related graph nodes |
|---|---|---|---:|---|---|
| _No verified pages yet_ | — | — | — | — | — |

---

## Observations

Observations are provisional findings. They may contain direct evidence,
inferences, open questions, or contradictions.

### By Domain

| Domain | Page | Confidence | Summary | Sources | Last updated | Related graph nodes |
|---|---|---|---|---:|---|---|
| _No observation pages yet_ | — | — | — | — | — | — |

---

## Decisions

Explicit user, team, or organizational decisions. These are not necessarily
code-derived facts; each entry must retain its original decision source.

| Decision page | Summary | Decision source | Date | Related graph nodes |
|---|---|---|---|---|
| _No decision pages yet_ | — | — | — | — |

---

## Incidents and Postmortems

Rollback events, autonomous-loop failures, and documented recovery findings.

| Incident page or log entry | Summary | Status | Date |
|---|---|---|---|
| _No incidents yet_ | — | — | — |

---

## Open Research Areas

Unresolved domains, contradiction clusters, or question groups requiring
additional code review, testing, git-history review, or `help-me` research.

| Topic | Status | Related questions | Related pages |
|---|---|---|---|
| _No open research areas yet_ | — | — | — |

---

## Index Maintenance Rules

- `skills/ingest-source/SKILL.md` adds or updates observation entries.
- `skills/promote/SKILL.md` adds verified entries and updates superseded
  observation entries.
- `skills/lint-wiki/SKILL.md` flags pages absent from this index, stale
  entries, missing sources, and broken links.
- `skills/query-wiki/SKILL.md` reads this index before opening page bodies.
- Do not remove historical entries merely because a claim was disproven.
  Mark it contradicted, superseded, or historical and link to the later
  evidence.
