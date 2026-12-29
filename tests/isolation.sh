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
# A real bubblewrap boundary for both sides of the text API worker.
python3 -IB - "$(dirname "$cli")" <<'PY'
import json,sys
sys.path.insert(0,sys.argv[1])
from repo_guard.broker import transform
spec={"provider":"openai","model":"demo","options":["verified"],"limit":512,"prompt":"sample"}
body=transform("request",spec,True)
assert body["messages"][-1]["content"]=="sample"
assert "tools" not in body
spec["raw"]=json.dumps({"id":"test","usage":{"prompt_tokens":33,"completion_tokens":8},"choices":[{"finish_reason":"stop","message":{"content":json.dumps({"verdict":"verified","evidence":"example"})}}]})
assert transform("response",spec,True)["verdict"]=="verified"
print("PASS: sandboxed API request and response workers")
PY
