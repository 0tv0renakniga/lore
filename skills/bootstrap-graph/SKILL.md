# Skill: bootstrap-graph

## Purpose

Create or refresh a deterministic seed graph for a target codebase before
agentic work begins.

This skill produces structural graph nodes from a **separate full-content
dump** of the target repository. It does not consume output from
`utils/qad_gitingest.py`.

- `utils/qad_gitingest.py` creates a human-readable tree/count digest.
- This skill creates a parser-readable content dump for
  `scripts/bootstrap_graph.py`.

The seed graph is intentionally shallow and deterministic. It is a routing
starting point, not an authoritative understanding of the codebase.

## Trigger

Run when:

- `graph/nodes.yaml` does not exist;
- onboarding a new pilot repository;
- a target repository has materially changed;
- the user explicitly requests a graph re-seed;
- linting identifies stale structural nodes.

## Inputs

Required:

- Target repository path
- `scripts/bootstrap_graph.py`
- `skills/bootstrap-graph/content_dump_template.md`
- Git repository with a clean or intentionally documented working tree

Optional:

- `utils/qad_gitingest.py` output for human review only
- Exclusion list for generated directories, secrets, binaries, and vendored code

## Safety Rules

1. Never include `.git/`, virtual environments, dependency caches, build
   artifacts, binaries, secrets, private keys, `.env` files, or large
   generated files in a content dump.
2. Never treat the generated graph as verified behavioral knowledge.
   Auto-generated `code` and `doc` nodes begin with `verified: false`.
3. Do not hand-edit auto-generated `layer: code` or `layer: doc` nodes in
   `graph/nodes.yaml`. Regenerate them from a new dump instead.
4. Preserve agent-authored rule/skill nodes and cross-node relationships.
   Before replacing a graph, back up or merge existing agent-authored
   nodes and `graph/edges.yaml`.
5. Do not run an unattended Phase 3 loop from a newly bootstrapped graph.
   A re-seed returns the affected domain to Phase 1 or Phase 2 review.

## Procedure

### 1. Inspect the Repository

Confirm:

- target path exists;
- it is the intended repository;
- `git status` is understood;
- there are no sensitive files that would be copied into the content dump;
- source-language extensions are known.

Optionally create a tree-only human digest:

```bash
python utils/qad_gitingest.py <target-repo> docs/<repo>-tree.md
```
This is for human inspection only. Do not pass it to
`scripts/bootstrap_graph.py`.

### 2. Create the Full-Content Dump

Create a text dump that follows
`skills/bootstrap-graph/content_dump_template.md`.

Each included file must use this exact delimiter form:

```text
================================================
File: relative/path/to/file.ext
================================================
<file contents>
```
Use paths relative to the target repository root.

Include source code, tests, relevant documentation, and small configuration
files. Exclude files covered by the safety rules.

Record:

- dump creation time;
- target repository commit hash;
- excluded path patterns;
- included file count.

### 3. Generate a Fresh Structural Graph

Run:

```bash
python scripts/bootstrap_graph.py <content-dump-path> -o /tmp/opencode/staging_nodes.yaml
```
Review the generated output for:

- plausible node count;
- expected paths;
- expected language/document headings;
- no obvious binary, secret, or generated-content inclusion;
- no zero-node result.

The current parser supports Python (`def`, `class`) and Markdown headings.
If the pilot repository uses another language, record the limitation in
`wiki/log.md`; do not pretend the graph covers unsupported symbols.

### 4. Merge, Do Not Blindly Overwrite

Compare generated nodes against the existing graph.

- Preserve `layer: conventions/core`, `layer: conventions/domain`, and
  `layer: skill` nodes.
- Preserve manually maintained relationships in `graph/edges.yaml`.
- Replace only stale auto-generated `layer: code` and `layer: doc` nodes.
- Remove obsolete generated nodes only when their source path no longer
  exists in the current repository/dump.

After review, write the generated nodes to the generated layer and run the
safe merge (which never rewrites `graph/nodes.yaml` or `graph/edges.yaml`):

```bash
python scripts/bootstrap_graph.py <content-dump-path> -o /tmp/opencode/staging_nodes.yaml
python scripts/merge_graph_nodes.py --source /tmp/opencode/staging_nodes.yaml
python scripts/validate_graph.py
```
### 5. Add Only Coarse Structural Edges

Create initial edges only when their basis is objective:

- same source directory;
- same file/module;
- direct import/call relationship confirmed from code;
- explicit documentation reference;
- same unambiguous domain trigger.

Do not infer architectural intent, historical rationale, or behavioral
rules during bootstrap. Those belong in wiki observations and must later be
verified.

### 6. Record and Checkpoint

Append a `bootstrap` entry to `wiki/log.md` containing:

- target repository;
- commit hash;
- content-dump path or identifier;
- inclusions/exclusions;
- generated node count;
- known parser limitations;
- whether this was an initial seed or re-seed.

Then use `skills/checkpoint/SKILL.md`:

```text
commit message: chore: bootstrap graph seed
tag: checkpoint/bootstrap
```
## Expected Output

- Updated `graph/nodes.yaml`
- Updated `graph/edges.yaml` only with coarse, evidence-based edges
- A logged bootstrap event in `wiki/log.md`
- Git commit and `checkpoint/bootstrap` tag
- Phase 1 readiness for the bootstrapped domain

## Failure Handling

| Condition | Required action |
|---|---|
| Content dump contains sensitive or binary material | Delete the dump if appropriate, revise exclusions, regenerate; do not commit sensitive content |
| Parser creates zero nodes unexpectedly | Verify delimiters and supported file types; log limitation |
| Existing agent-authored nodes would be overwritten | Stop; merge generated and maintained layers instead |
| Target codebase lacks Python/Markdown support | Record limitation; extend parser in a separate task with tests |
| Generated graph is implausibly large | Review exclusions; avoid loading/committing generated/vendor files |
| Re-seed conflicts with active iteration | Finish or checkpoint the iteration first; do not mutate routing metadata mid-task |
