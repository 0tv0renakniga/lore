# Content Dump Template for `bootstrap_graph.py`

This template defines the full-content dump format consumed by:

```bash
python scripts/bootstrap_graph.py <content-dump-path> -o .cache/staging_nodes.yaml
python scripts/merge_graph_nodes.py --source .cache/staging_nodes.yaml
```
`utils/qad_gitingest.py --content` produces this format directly from
`graph/pilot_scope.yaml`; without `--content` it produces a tree-only digest
for human review.

---

## Required File Delimiter

Every source file must be represented using this exact structure:

```text
================================================
File: relative/path/from/repository/root.ext
================================================
<verbatim file contents>
```
Example:

```text
================================================
File: src/checkout.py
================================================
def validate_cart(cart):
    return all(item.in_stock for item in cart)


class CheckoutSession:
    pass

================================================
File: docs/architecture.md
================================================
# Checkout Architecture

## Payment Flow

The service validates a cart before creating a checkout session.
```
The `File:` path must be:

- relative to the target repository root;
- normalized with forward slashes (`/`);
- unique within the dump;
- representative of the original file's extension.

---

## Recommended Included Files

Include, when relevant:

```text
src/**/*.py
tests/**/*.py
docs/**/*.md
README.md
pyproject.toml
requirements*.txt
Makefile
small project configuration files
```
---

## Required Exclusions

Never include:

```text
.git/
.venv/
venv/
node_modules/
__pycache__/
dist/
build/
coverage/
*.pyc
*.png
*.jpg
*.jpeg
*.gif
*.pdf
*.zip
*.tar
*.gz
.env
.env.*
*.pem
*.key
credentials*
secrets*
```
Also exclude large generated code, dependency lockfiles if they are not
relevant to routing, and any file containing sensitive data.

---

## Dump Metadata Convention

Place optional metadata before the first file delimiter:

```text
Repository: example-project
Commit: abc1234
Generated: 2026-12-04T01:07:00-08:00
Included files: 18
Excluded patterns: .git/, .venv/, __pycache__/, *.env
```
`bootstrap_graph.py` ignores this preamble and begins parsing at the first
`File:` delimiter.

---

## Validation Checklist

Before running the parser, verify:

- [ ] Every file uses the exact equals-sign delimiter format.
- [ ] Every file path is relative to repository root.
- [ ] No file appears twice.
- [ ] Excluded/sensitive files are absent.
- [ ] Included source files are plain text.
- [ ] The dump contains at least one supported file type (`.c`, `.h`, `.py`,
      `.for`, `.f90`, or `.md`).
- [ ] The dump is not committed unless the repository explicitly permits it.

> The dump is an intermediate artifact. `scripts/regen_target_graph.sh` stores
> it in the gitignored `.cache/` directory.
