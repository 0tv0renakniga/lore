#!/usr/bin/env bash
# Regenerate the target graph reproducibly from graph/pilot_scope.yaml.
#
# Steps: content dump -> bootstrap -> merge dry-run -> merge -> provenance ->
# validate --check-sources. Staging artifacts live in the gitignored .cache/
# directory. Run this on a clean tree; commit the regenerated graph before
# re-running to confirm idempotence.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

SCOPE_FILE="${SCOPE_FILE:-graph/pilot_scope.yaml}"

eval "$(uv run python - "$SCOPE_FILE" <<'PY'
import shlex
import sys
import yaml

scope = yaml.safe_load(open(sys.argv[1], encoding="utf-8")) or {}
bootstrap = scope.get("bootstrap", {})
print(f"TARGET_REPO={shlex.quote(str(scope['target_repo']))}")
print(f"CONTENT_DUMP={shlex.quote(str(bootstrap['content_dump']))}")
print(f"STAGING_NODES={shlex.quote(str(bootstrap['staging_nodes']))}")
PY
)"

mkdir -p .cache

echo "==> content dump"
uv run python utils/qad_gitingest.py --content \
  --scope-file "$SCOPE_FILE" \
  --root "$TARGET_REPO" \
  -o "$CONTENT_DUMP"

echo "==> bootstrap"
uv run python scripts/bootstrap_graph.py "$CONTENT_DUMP" -o "$STAGING_NODES"

echo "==> merge dry-run"
uv run python scripts/merge_graph_nodes.py --source "$STAGING_NODES" --dry-run

echo "==> merge"
uv run python scripts/merge_graph_nodes.py --source "$STAGING_NODES"

echo "==> provenance"
uv run python scripts/record_provenance.py --scope "$SCOPE_FILE"

echo "==> validate"
uv run python scripts/validate_graph.py --check-sources

echo "Regeneration complete. Review graph/nodes.yaml and graph/edges.generated.yaml."
