# First supervised iteration

This document is the runbook for the **first** Phase 1 iteration of the lore
loop. It assumes Steps 1–13 are complete and the graph, task queue, and
guards have been verified. Do not run these commands unattended.

## Preconditions

Run these checks from the repository root:

```bash
git status --short          # must be empty
git tag --list 'checkpoint/*'
uv run pytest -q
uv run python scripts/validate_graph.py --check-sources
uv run python scripts/loop.py --dry-run --phase 1
```

Expected:

- `git status --short` prints nothing.
- `uv run pytest -q` passes (83 passed at the time of writing; 2 pre-existing
  test_navigate_graph.py failures unrelated to this pilot).
- Graph validation prints `Validation PASSED` and `Sources PASSED`.
- The dry run prints `Selected task: T001` and the fully rendered prompt,
  and writes no files or git state.

`wiki/questions.md` must have no unresolved entries under `## Blocking`.
`tasks/queue.yaml` must have `T001` in `pending`.

## 1. Confirm the agent launcher

`loop_thresholds.yaml` ships with `agent_command: "stub"`. The loop refuses to
run outside `--dry-run` while that stub is set. The proposed launcher
(verified against `opencode run --help`, v2.3.2) is already present as a
commented block:

```yaml
# agent_command:
#   - opencode
#   - run
#   - --file
#   - "{prompt_file}"
#   - "Execute the attached iteration prompt exactly as written."
agent_command: "stub"
```

To enable it, replace the final `agent_command: "stub"` line with the
uncommented list. Keep `--auto` out for the first supervised run so permission
prompts stay visible. Commit that change **before** starting, so the loop's
pre-run dirty check sees a clean tree:

```bash
git add loop_thresholds.yaml
git commit -m "chore(loop): enable the supervised opencode launcher"
```

## 2. Run exactly one iteration

```bash
uv run python scripts/loop.py --max-iterations 1 --phase 1
```

What the driver does:

1. Refuses to start if any changed file is outside
   `wiki/`, `graph/`, `tasks/`, `prompts/`, or the task scope.
2. Writes the rendered prompt to `wiki/iterations/iter-1-prompt.md`.
3. Runs `agent_command` with `shell=False` and a 1800-second timeout.
4. Reads and validates `wiki/iterations/iter-1-result.json`.
5. Marks `T001` `done` or `blocked` from `status`.
6. Halts and demotes one phase if any path outside the allowlist changed.
7. On success, commits and tags `checkpoint/iter-1`.

## 3. Post-run inspection

Run every item and read the output before doing anything else:

```bash
git status --short
git log --oneline -5
git tag --list 'checkpoint/iter-*'
grep -n "status:" tasks/queue.yaml
uv run python scripts/validate_result.py wiki/iterations/iter-1-result.json
uv run python scripts/check_wiki_schema.py
uv run python scripts/validate_graph.py --check-sources
uv run pytest -q
git show --stat checkpoint/iter-1
```

Checklist:

- [ ] `git status --short` is empty.
- [ ] `checkpoint/iter-1` exists and points at the iteration commit.
- [ ] `T001` is `done` (or `blocked` with a question in `wiki/questions.md`).
- [ ] `iter-1-result.json` passes validation.
- [ ] New/changed files are limited to `wiki/`, `graph/`, `tasks/`, and the
      task scope (protected paths `test_codebase_clones/`, `src/`, `scripts/`,
      `conventions/core/`, `CLAUDE.md`, `loop_thresholds.yaml` are blocked for
      every task regardless of scope).
- [ ] The observation page cites real `file:line` locations; spot-check one
      against `test_codebase_clones/LANLGeoMag/AE8`.
- [ ] `wiki/index.md` and `wiki/log.md` mention the new page.
- [ ] All tests still pass (83 passed; 2 pre-existing unrelated failures).
- [ ] Independent verification passes: `scripts/verify_iteration.py --task T001`
      confirms schema validity, graph health, pytest suite, and citation
      correctness with quoted-text checks.

If the loop halted, read the newest `## incident` entry in `wiki/log.md`
first. It names the trigger and any forbidden paths.

## 4. Rollback (print only)

The loop never runs `git reset --hard`. If the iteration must be discarded,
inspect the diff, then run the rollback **yourself**:

```bash
# Inspect first.
git log --oneline checkpoint/bootstrap..HEAD
git diff checkpoint/iter-1^..checkpoint/iter-1

# Rollback command (PRINT ONLY; the loop does not execute this).
git reset --hard checkpoint/bootstrap
```

If you only want to undo the iteration commit but keep its files staged:

```bash
git reset --soft checkpoint/iter-1^
```

After any rollback, reset the task status to `pending`, remove the stale
`wiki/iterations/iter-1-*` files, and re-run the preconditions above.

## 5. Continuing

For the next supervised iteration, keep `--max-iterations 1` and inspect after
each run. Raise the limit only after several clean, human-reviewed iterations.
