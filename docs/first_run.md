# First supervised iteration

This document is the runbook for the **first** Phase 1 iteration of the lore
loop. It assumes Steps 1-19 are complete and the graph, task queue, write
guards and independent verification have been verified. Do not run these
commands unattended.

## Preconditions

Run these checks from the repository root:

```bash
git status --short          # must be empty
git log --oneline -5
git tag --list 'checkpoint/*'
uv run pytest -q
uv run python scripts/validate_graph.py --check-sources
uv run python scripts/loop.py --dry-run --phase 1
```

Expected:

- `git status --short` prints nothing.
- `uv run pytest -q` reports **zero failures and zero errors**. Record the
  passed count in your notes. `scripts/verify_iteration.py` runs the same
  suite after the agent exits, so any failing test would make the iteration
  fail for reasons unrelated to the agent. **If anything fails, stop here, fix
  it, commit the fix, and re-run this section from the top. Do not launch with
  a known failing test.**
- Graph validation prints `Validation PASSED` and `Sources PASSED`.
- The dry run prints `Selected task: T001` and the fully rendered prompt, and
  writes no files or git state.

Also confirm:

- `wiki/questions.md` has no unresolved entries under `## Blocking`.
- `tasks/queue.yaml` has `T001` in `pending`, and it is the first pending task.
- `wiki/phase.yaml` shows `phase: 1`.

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

Before enabling it, run `opencode run --help` and confirm the flags still match.
Then do one throwaway check **outside the loop**, in a scratch directory
(for example `opencode run "reply with the word ok"`), to see how opencode
behaves non-interactively. Without `--auto`, a run may stall on a permission
prompt until the 1800-second timeout.

To enable the launcher, replace the final `agent_command: "stub"` line with the
uncommented list. Keep `--auto` out for the first supervised run so permission
prompts stay visible. Commit that change **before** starting, so the loop's
pre-run dirty check sees a clean tree:

```bash
git add loop_thresholds.yaml
git commit -m "chore(loop): enable the supervised opencode launcher"
git status --short          # must be empty
```

## 2. Create the rollback tag

Immediately after the launcher commit, with a clean tree, tag the exact state
you will roll back to if the iteration goes wrong:

```bash
git tag checkpoint/pre-iter-1
git tag --list 'checkpoint/pre-iter-*'
```

This is an operator tag, not a loop tag. **`checkpoint/pre-iter-1` is the
rollback target for the first run.** Do not use `checkpoint/bootstrap`: it
points at the commit from before the parser recall fix, the generated edges,
the loop hardening and the verification layer, so resetting to it would erase
that work. If you need to re-run after a rollback, create a new tag first
(`checkpoint/pre-iter-1b`, `checkpoint/pre-iter-1c`, and so on).

## 3. Run exactly one iteration

```bash
uv run python scripts/loop.py --max-iterations 1 --phase 1
```

What the driver does:

1. Refuses to start (exit code 3) if any changed file is outside the
   allowlist (`wiki/`, `graph/`, `tasks/`, `prompts/`, or the task scope),
   and names the offending files.
2. Picks the first `pending` task, renders `prompts/iteration.md`, and writes
   the prompt to `wiki/iterations/iter-1-prompt.md`.
3. Runs `agent_command` with `shell=False` and a 1800-second timeout. On
   timeout the whole process group is killed and the iteration fails closed.
4. Checks every changed and untracked path against the allowlist and
   `protected_paths`. For read-only tasks such as T001, the write allowlist is
   only `wiki/`, `tasks/queue.yaml` and `graph/`: the task scope grants read
   access, not write access. A forbidden path halts the loop, demotes one
   phase, logs the offending files and leaves the task `pending`.
5. Runs `scripts/verify_iteration.py`, which computes schema validity, graph
   health, test results, citation validity and the task's acceptance fields
   itself, instead of trusting the agent's result JSON. A mismatch between
   claimed and computed values counts as a failure.
6. Reads and validates `wiki/iterations/iter-1-result.json`, and marks `T001`
   `done` or `blocked`.
7. On success, commits an explicit allowlist of paths (never `git add -A`)
   and tags `checkpoint/iter-1`.

## 4. Post-run inspection

Run every item and read the output before doing anything else:

```bash
git status --short
git log --oneline -5
git tag --list 'checkpoint/iter-*'
grep -n "status:" tasks/queue.yaml
cat wiki/phase.yaml
tail -40 wiki/log.md
uv run python scripts/validate_result.py wiki/iterations/iter-1-result.json
uv run python scripts/verify_iteration.py --task T001
uv run python scripts/check_wiki_schema.py
uv run python scripts/validate_graph.py --check-sources
uv run pytest -q
git show --stat checkpoint/iter-1
```

Checklist:

- [ ] `git status --short` is empty.
- [ ] `checkpoint/iter-1` exists and points at the iteration commit.
- [ ] `checkpoint/pre-iter-1` still points at the pre-run commit.
- [ ] `T001` is `done` (or `blocked` with a question in `wiki/questions.md`).
- [ ] `iter-1-result.json` passes validation.
- [ ] `verify_iteration.py --task T001` passes, and its computed values agree
      with the result JSON.
- [ ] New and changed files are limited to `wiki/`, `graph/` and
      `tasks/queue.yaml`. Nothing under the protected paths
      (`test_codebase_clones/`, `src/`, `scripts/`, `conventions/core/`,
      `CLAUDE.md`, `loop_thresholds.yaml`) changed, regardless of task scope.
- [ ] The observation page cites real `file:line` locations. Spot-check at
      least three by hand against `test_codebase_clones/LANLGeoMag/AE8`,
      for example `sed -n '<line-3>,<line+3>p' <file>`, and confirm the cited
      line is the thing claimed, not just something nearby.
- [ ] The page's claims are true, not only its citations: which file holds each
      declaration and definition, and whether the C and Fortran versions are
      distinguished correctly.
- [ ] `wiki/index.md` and `wiki/log.md` mention the new page.
- [ ] `uv run pytest -q` has zero failures.

If the loop halted, read the newest `## incident` entry in `wiki/log.md`
first. It names the trigger and any forbidden paths.

## 5. Rollback (print only)

The loop never runs `git reset --hard`. If the iteration must be discarded,
inspect the diff first, then run the rollback **yourself**:

```bash
# Inspect first.
git log --oneline checkpoint/pre-iter-1..HEAD
git diff checkpoint/pre-iter-1..HEAD

# Rollback command (PRINT ONLY; the loop does not execute this).
git reset --hard checkpoint/pre-iter-1
```

The rollback target is `checkpoint/pre-iter-1`, **not** `checkpoint/bootstrap`.

If you only want to undo the iteration commit but keep its files staged:

```bash
git reset --soft checkpoint/iter-1^
```

`git reset --hard` does not remove untracked files. If the loop halted before
committing, check for leftovers and remove them yourself:

```bash
git status --short
git clean -n wiki/iterations/      # preview only; add -f to delete
```

After any rollback:

1. Confirm `tasks/queue.yaml` shows `T001` as `pending` (the reset restores
   it, but verify).
2. Confirm `wiki/phase.yaml` shows the phase you intend to be in.
3. Remove stale `wiki/iterations/iter-1-*` files if any remain.
4. Create a fresh tag (`checkpoint/pre-iter-1b`) before the next attempt.
5. Re-run the Preconditions section from the top.

## 6. Continuing

For the next supervised iteration, keep `--max-iterations 1`, create a new
`checkpoint/pre-iter-<n>` tag from a clean tree, and inspect after each run.
Raise the limit only after several clean, human-reviewed iterations. Do not
enable `--auto` or move to Phase 2 before then.

