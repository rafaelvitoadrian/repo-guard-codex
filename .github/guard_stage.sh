#!/usr/bin/env bash
set -euo pipefail
cd target
cli="$GITHUB_WORKSPACE/trusted/plugins/repo-guard/skills/review-repo/scripts/guard.py"
policy="$GITHUB_WORKSPACE/trusted/.github/review-policy.md"
common=(--provider="$PROVIDER" --model="$MODEL" --evidence "$policy" --send --agents="$LIMIT" --budget="$BUDGET")
if [[ -n "$REASONING" ]]; then common+=(--reasoning="$REASONING"); fi
if [[ "$PROVIDER" != codex || "${RG_REQUIRE_SEALED:-}" == true ]]; then common+=(--sealed); fi
case "$1" in
  verify)
    if [[ -n "$BASE" ]]; then common+=(--base="$BASE"); fi
    if [[ -n "${PRIOR:-}" ]]; then common+=(--prior-head="$PRIOR"); fi
    rc=0
    python3 -IB "$cli" ci-review --source --head="$HEAD_SHA" --fail-on="${THRESHOLD:-high}" --min-confidence="${MINIMUM:-any}" --output "$RUNNER_TEMP/verified" "${common[@]}" > "$RUNNER_TEMP/review.log" || rc=$?
    python3 -IB "$cli" receipt "$RUNNER_TEMP/verified" "$rc"
    ;;
  propose)
    if [[ -n "${REVIEW_DIGEST:-}" ]]; then
      python3 -IB "$cli" restore "$RUNNER_TEMP/verified" "$REVIEW_DIGEST"
    fi
    # A second job must inherit the first job's decision, even on a blocked review.
    python3 -IB - "$RUNNER_TEMP/verified/report.json" "${THRESHOLD:-high}" "${MINIMUM:-any}" <<'PYTHON'
import json,sys
from pathlib import Path
policy = json.loads(Path(sys.argv[1]).read_bytes())["policy"]
if (policy["threshold"], policy["minimum"]) != tuple(sys.argv[2:]):
    raise SystemExit("Kebijakan patch berbeda dari hasil panel")
PYTHON
    count=$(python3 -I -c 'import json,sys; print(len(json.load(open(sys.argv[1]))["rows"]))' "$RUNNER_TEMP/verified/verified.json")
    if [[ "$count" -gt 0 ]]; then
      rc=0
      python3 -IB "$cli" draft latest --select all --verify-patches --revise --max-output 4096 "${common[@]}" > "$RUNNER_TEMP/patch.log" || rc=$?
      if [[ "$rc" != 0 && "$rc" != 3 ]]; then exit "$rc"; fi
      if [[ "$rc" == 3 ]]; then echo "::warning::Some proposals were not approved. Inspect PATCH_STATUS.md."; fi
      python3 -IB "$cli" export latest "$RUNNER_TEMP/patch-review"
      if [[ "$rc" == 3 ]] && ! python3 -I -c 'import json,sys; sys.exit(0 if json.load(open(sys.argv[1])).get("patch") else 1)' "$RUNNER_TEMP/patch-review/report.json"; then
        echo "::notice::Review completed with no approved proposals."
        exit 0
      fi
      python3 -IB "$cli" check-worktree latest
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
