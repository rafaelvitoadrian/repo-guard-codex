#!/usr/bin/env bash
# Linux only: confirm that the isolated report and severity gate use committed data.
set -eu
cd "$(dirname "$0")/.."
cli="$PWD/plugins/repo-guard/skills/review-repo/scripts/guard.py"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp -R tests/fixture "$tmp/demo"
cd "$tmp/demo"
git init -q
git add .
git -c user.name=Demo -c user.email=demo@example.org commit -qm snapshot
echo bad > reports/sample.json
python3 -IB "$cli" ci --isolated --output isolated --require-reports --strict
test -s isolated/results.sarif
result=0
python3 -IB "$cli" ci --isolated --output policy --fail-on low || result=$?
test "$result" = 3
test -s policy/findings.jsonl
echo 'PASS: isolated CI and policy exit status'
