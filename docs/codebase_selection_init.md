## Selecting Test Codebases

**Goldilocks criteria for a pilot repo:**

Too trivial (avoid)	Too complex (avoid)	Right size (target)
Single file, no tests	Microservices, multiple languages, CI/CD, auth layers	15–40 files, 1 language
No real bugs/ambiguity to resolve	Needs institutional/tribal knowledge to understand	Has a `tests/` folder with some passing, some failing
No branching logic worth a graph	Architecture itself is unclear even to humans	Has 1–2 genuine "why does this workaround exist" spots
Loop converges in 1 iteration (no data)	Loop never converges (no signal on tuning)	Natural scope for 5–15 `until-done` iterations

**Concrete recipe — don't build one from scratch, *pick* one:**

1. Take a **small, real open-source project** (not a toy) — e.g., a single-purpose CLI tool, a small Flask/FastAPI service, a 20-30 file Python package with partial test coverage. Target repos with ⭐ 50–2,000 stars — mature enough to have real conventions, small enough to read in full.
2. **Deliberately degrade it slightly** before the first run: delete a few comments, remove a README section, introduce one intentional "legacy workaround" comment without explanation. This manufactures the exact ambiguity-requiring-`help-me` scenarios you want to test, on your schedule rather than waiting to stumble on them.
3. Give it a **real but bounded task** — not "improve this codebase" (too open-ended, no completion signal) but something with a crisp DONE condition: "add input validation to endpoint X and make test Y pass," "refactor module Z to remove duplicate logic, all existing tests must still pass."
4. Budget for **2-3 throwaway pilot runs** before you trust any tuning (phase-gate thresholds `K`, `N`, `α/β/γ` weights) — treat the first pilot as calibration data, not a production run.

This gives you a controlled environment to observe: does Phase 1→2→3 transition actually trigger sensibly? Does the promotion engine correctly catch the manufactured ambiguity? Does rollback actually recover from an induced bad promotion?

---
