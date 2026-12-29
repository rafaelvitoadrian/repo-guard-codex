#!/usr/bin/env bash
# Only touches a disposable Codex home and fixture repository.
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export CODEX_HOME="$tmp/home"
mkdir "$CODEX_HOME" "$tmp/src" "$tmp/bin" "$tmp/candidate"
git archive v7.0.0 | tar -xf - -C "$tmp/src"
cp -R .agents plugins "$tmp/candidate/"
cp -R tests/fixture "$tmp/demo"
git -C "$tmp/demo" init -q
git -C "$tmp/demo" add .
git -C "$tmp/demo" -c user.name=Demo -c user.email=test@example.org commit -qm demo
codex plugin marketplace add "$tmp/src"
install_check() {
  codex plugin add repo-guard@rafael-tools
  codex plugin list | grep -F "$1"
  local guard
  guard=$(find "$CODEX_HOME/plugins/cache" -name guard.py -path "*/$1/*" -print -quit)
  test -f "$guard"
  python3 -IB "$guard" install-cli --bin-dir "$tmp/bin"
  "$tmp/bin/repo-guard" --version | grep -F "$1"
}
install_check 7.0.0
cd "$tmp/demo"
"$tmp/bin/repo-guard" triage reports
old=$(find .git/repo-guard -name state.json -print -quit)
before=$(git hash-object "$old")
mv "$tmp/src" "$tmp/seven"
mv "$tmp/candidate" "$tmp/src"
install_check 8.0.0-rc.1
"$tmp/bin/repo-guard" show latest | grep -F 'DEMO-RETENTION'
"$tmp/bin/repo-guard" triage reports
mv "$tmp/src" "$tmp/candidate"
mv "$tmp/seven" "$tmp/src"
install_check 7.0.0
"$tmp/bin/repo-guard" show "$(basename "$(dirname "$old")")" | grep -F 'DEMO-RETENTION'
test "$before" = "$(git hash-object "$old")"
git diff --quiet HEAD
echo 'PASS upgrade and rollback, original journal unchanged'
