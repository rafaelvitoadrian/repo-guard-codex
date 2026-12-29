#!/usr/bin/env bash
# Replay the composite action shell step without GitHub credentials or a runner.
set -euo pipefail
cd "$(dirname "$0")/.."
export GITHUB_ACTION_PATH=$PWD
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export RUNNER_TEMP=$tmp GITHUB_WORKSPACE=$tmp GITHUB_OUTPUT=$tmp/output GITHUB_STEP_SUMMARY=$tmp/summary
export RG_REPO=target RG_DIR=reports RG_EFFORT=deep RG_REQUIRED=true RG_STRICT=true
# Extract the last literal run block (no YAML package needed).
sed -n '/^      run: |$/,$p' action.yml | tail -n +2 | sed 's/^        //' > "$tmp/run.sh"
test -s "$tmp/run.sh"
cp -R tests/fixture "$tmp/target"
cd "$tmp/target"
git init -q
git config user.name Demo
git config user.email test@example.org
git add sample.py
git commit -qm base
RG_BASE=$(git rev-parse HEAD)
export RG_BASE
git add reports
git commit -qm head
RG_HEAD=$(git rev-parse HEAD)
export RG_HEAD
bash "$tmp/run.sh"
out=$(sed -n 's/^directory=//p' "$GITHUB_OUTPUT")
grep -q "^verdict=pass" "$GITHUB_OUTPUT"
test -s "$out/receipt.json"
test -s "$out/index.html"
grep -qF 'Baru **1**' "$GITHUB_STEP_SUMMARY"
grep -qF 'line-present' "$out/REPORT.md"
echo "Invalid" > reports/sample.json
git add reports
git commit -qm malformed
RG_HEAD=$(git rev-parse HEAD)
if bash "$tmp/run.sh" 2>"$tmp/error"; then exit 1; fi
grep -q 'Invalid JSON' "$tmp/error"
echo 'PASS: action summary, report artifacts, malformed input'
git checkout -q HEAD~1
RG_HEAD=$(git rev-parse HEAD)
export RG_THRESHOLD=low
status=0
bash "$tmp/run.sh" || status=$?
test "$status" = 3
echo 'PASS: action blocks at configured severity'
