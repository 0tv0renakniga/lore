# Iteration {iteration} — Phase {phase}

You are one fresh-context iteration of the lore loop. Do exactly one task.

## Task

- ID: {task_id}
- Title: {task_title}
- Intent keywords: {intent}
- Scope: {scope}

## Acceptance

{acceptance}

## Required procedure

1. Read `CLAUDE.md` first.
2. Select context with:

   ```bash
   uv run python scripts/navigate_graph.py --intent "{intent}" --domain target
   ```

   Load only the nodes returned by that command. Do not preload
   `conventions/`, `skills/`, or `wiki/pages/` wholesale.
3. Do exactly ONE task from `tasks/queue.yaml`: `{task_id}`. Do not start any
   other task.
4. Write findings as an observation page in `wiki/pages/observations/` using
   the front-matter required by `wiki/SCHEMA.md`.
5. Append an entry to `wiki/log.md` and update `wiki/index.md` so the new page
   is discoverable.
6. Write `wiki/iterations/iter-{iteration}-result.json` as a JSON object with
   exactly these keys:
   - `test_failure_rate`: number in `[0.0, 1.0]`
   - `new_contradictions`: integer `>= 0`
   - `promotion_reverify_failures`: integer `>= 0`
   - `verified_promotions`: integer `>= 0`
   - `summary`: non-empty string
   - `status`: `"done"` or `"blocked"`

   Example:

   ```json
   {
     "test_failure_rate": 0.0,
     "new_contradictions": 0,
     "promotion_reverify_failures": 0,
     "verified_promotions": 0,
     "summary": "Wrote the T001 structural observation page.",
     "status": "done"
   }
   ```

7. Do not modify `test_codebase_clones/` or anything under `src/`, `scripts/`,
   or `conventions/core/` during this Phase 1 pilot task. This task is
   read-only.
8. In Phase 1, if the task is ambiguous, append a blocking question to
   `wiki/questions.md`, set `"status": "blocked"` in the result JSON, and stop.
   Do not guess.

## Stop conditions

- Stop after the one task and its result JSON.
- Do not create `checkpoint/*` tags; the loop driver does that.
