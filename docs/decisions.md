# Decisions

Resolved design decisions for the `lore` pilot. These are no longer open
questions; code and configuration must match this file.

## D1 — Pilot scope: LANLGeoMag `AE8/` only

- **Date:** 2026-12-04
- **Status:** resolved
- **Decision:** Phase 0 bootstraps only `test_codebase_clones/LANLGeoMag/AE8/`.
  The scope is recorded in `graph/pilot_scope.yaml`.
- **Rationale:** The directory is small (25 files, C and fixed-form Fortran),
  self-contained, and exercises the parser without pulling in the whole repo.

## D2 — Agent launch is configurable via `agent_command`

- **Date:** 2026-12-04
- **Status:** resolved
- **Decision:** `loop_thresholds.yaml` at the repository root defines
  `agent_command` with placeholders `{prompt_file}`, `{iteration}`, `{phase}`,
  and `{intent}`. The committed value is the intentional stub `"stub"`.
  `scripts/loop.py` refuses to run outside `--dry-run` while the stub is set.
- **Rationale:** The harness must not hard-code an agent vendor, and an
  unattended run must fail closed rather than silently do nothing.

## D3 — Phase state lives in `wiki/phase.yaml`

- **Date:** 2026-12-04
- **Status:** resolved
- **Decision:** `scripts/loop.py` reads and writes `wiki/phase.yaml` for
  `phase`, `iteration`, `consecutive_clean_iterations`, `verified_promotions`,
  `last_checkpoint`, and `last_demotion`.
- **Rationale:** Phase state is agent-owned wiki state and must survive fresh
  context between iterations.

## D4 — `utils/qad_gitingest.py` replaces external `gitingest`

- **Date:** 2026-12-04
- **Status:** resolved
- **Decision:** Content dumps are produced locally by
  `utils/qad_gitingest.py --content`, scoped by `graph/pilot_scope.yaml`.
  Tree mode still uses the `tree` CLI; content mode is pure Python.
- **Rationale:** The bootstrap must be reproducible offline and must not send
  source to a third-party service.
