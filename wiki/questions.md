## 3. `wiki/questions.md`

```markdown
# Open Questions

This file is the persistent queue for `skills/help-me/SKILL.md`.

It records ambiguities that cannot be reliably resolved from code, tests, wiki
pages, graph metadata, or git history alone. Questions should be concise,
researchable, and specific about why the answer matters.

Do not use this file as a generic to-do list. It is for missing context,
organizational intent, business rules, historical rationale, or external
constraints.

---

## Queue Rules

1. Every question receives a stable ID:

   ```text
   Q-<YYYYMMDD>-<short-id>
   ```plaintext

   Example:

   ```text
   Q-20261204-checkout-retry-limit
   ```plaintext

2. Phase behavior:
   - **Phase 1:** material ambiguities are blocking; ask synchronously.
   - **Phase 2:** queue questions and continue only independent work.
   - **Phase 3:** queue questions asynchronously; halt only for genuine
     hard-blocking ambiguity.
3. Ask no more than three questions for one ambiguity.
4. State what the agent already checked before requesting human input.
5. Do not delete answered questions. Move them to **Answered** and link the
   source-ingested result.
6. Questions resolved by code, tests, or git history move to
   **Superseded / Closed** with their grounding evidence.

---

## Blocking

Questions that halt dependent work. In Phase 1, all material `help-me`
questions generally begin here.

