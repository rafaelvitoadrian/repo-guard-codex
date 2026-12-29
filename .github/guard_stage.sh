#!/usr/bin/env bash
set -euo pipefail
cd target
cli="$GITHUB_WORKSPACE/trusted/plugins/repo-guard/skills/review-repo/scripts/guard.py"
policy="$GITHUB_WORKSPACE/trusted/.github/review-policy.md"
common=(--provider="$PROVIDER" --model="$MODEL" --evidence "$policy" --send --agents="$LIMIT" --budget="$BUDGET")
if [[ -n "$REASONING" ]]; then common+=(--reasoning="$REASONING"); fi
case "$1" in
  verify)
    if [[ -n "$BASE" ]]; then common+=(--base="$BASE"); fi
    python3 -IB "$cli" ci-review --source --head="$HEAD_SHA" --fail-on off --output "$RUNNER_TEMP/verified" "${common[@]}" > "$RUNNER_TEMP/review.log"
    ;;
  propose)
    if python3 -I -c 'import json,sys;sys.exit(0 if json.load(open(sys.argv[1]))["rows"] else 1)' "$RUNNER_TEMP/verified/verified.json"; then
      python3 -IB "$cli" draft latest --select all --verify-patches --revise --max-output 4096 "${common[@]}" > "$RUNNER_TEMP/patch.log"
      python3 -IB "$cli" check-worktree latest
      python3 -IB "$cli" export latest "$RUNNER_TEMP/patch-review"
      python3 -I - "$REPO_GUARD_HOME" "$RUNNER_TEMP/patch-review" <<'PY'
import shutil,sys
from pathlib import Path
source,=Path(sys.argv[1]).glob("*/*/patches")
shutil.copytree(source,Path(sys.argv[2])/"patches")
PY
    fi
    ;;
  *) exit 2 ;;
esac
