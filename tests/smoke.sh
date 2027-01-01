#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
root=$PWD
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export CODEX_HOME="$tmp/home"
mkdir "$CODEX_HOME"
codex plugin marketplace add "$root"
codex plugin add repo-guard@rafael-tools
installed=$(find "$CODEX_HOME/plugins/cache" -name SKILL.md -print -quit)
cmp "$installed" plugins/repo-guard/skills/review-repo/SKILL.md
codex mcp list --json | python3 -I -c 'import json,sys; s, = [v for v in json.load(sys.stdin) if v["name"]=="repo-guard"]; assert s["enabled"] and s["transport"]["type"]=="stdio" and s["transport"]["args"][-1]=="mcp"'
checker="$(dirname "$installed")/scripts/check_patches.py"
git init -q "$tmp/demo"
cd "$tmp/demo"
echo A > sample
git add sample
git -c user.name=Test -c user.email=test@example.org commit -qm initial
base=$(git rev-parse HEAD)
mkdir patches
echo B > sample
git diff > patches/SEC-001.patch
git add sample
echo C > sample
git diff > patches/SEC-002.patch
git diff HEAD > patches/ALL_SECURITY_FIXES.patch
python3 "$checker" patches "$base"
cp patches/SEC-001.patch patches/ALL_SECURITY_FIXES.patch
if python3 "$checker" patches "$base" 2>error; then exit 1; fi
grep -q 'mismatched patches' error
test "$(git show :sample)" = B
test "$(cat sample)" = C
echo "PASS: inconsistent bundle rejected, staging and worktree preserved"
cli="$(dirname "$installed")/scripts/guard.py"
python3 -I -B "$cli" --version | grep -F 'Repo Guard 8.0.0-rc.4'
python3 -I -B "$cli" review "$root/tests/fixture/reports/sample.json" --effort deep
python3 -I -B "$cli" show latest | grep 'DEMO-RETENTION.*missing'
