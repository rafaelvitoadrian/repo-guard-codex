#!/usr/bin/env bash
# Build only the checked-in revision. Test the installed wheel outside the checkout.
set -euo pipefail
cd "$(dirname "$0")/../.."
: "${1:?Specify a new output directory}"
mkdir "$1"
dest="$(cd "$1" && pwd)"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
sha=$(git rev-parse HEAD)
export SOURCE_DATE_EPOCH
SOURCE_DATE_EPOCH=$(git show -s --format=%ct "$sha")
git archive "$sha" | tar -xf - -C "$tmp"
version=$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1]))["version"])' "$tmp/plugins/repo-guard/.codex-plugin/plugin.json")
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+(-rc\.[0-9]+)?$ ]]
prefix="repo-guard-codex-$version"
git archive --format=zip --prefix="$prefix/" -o "$dest/repo-guard-codex-v$version.zip" "$sha"
cd "$tmp"
python3 -m venv env
env/bin/python -m pip wheel --no-deps -w "$dest" .
env/bin/python -m pip install "$dest"/*.whl
env/bin/python -m pip check
env/bin/python -IB - "$dest" "$version" "$sha" <<'PY'
from pathlib import Path
import json, sys, zipfile, importlib.metadata
dest, version, sha = sys.argv[1:]
wheel_version = version.replace("-rc.", "rc")
if importlib.metadata.version("repo-guard-codex") != wheel_version:
    raise SystemExit("Wheel version mismatch")
if json.loads(Path("plugins/repo-guard/plugin.json").read_text())["version"] != version:
    raise SystemExit("Manifest mismatch")
archive, = Path(dest).glob("*.zip")
wheel, = Path(dest).glob("*.whl")
with zipfile.ZipFile(archive) as z, zipfile.ZipFile(wheel) as w:
    if z.comment != sha.encode() or z.testzip() or w.testzip():
        raise SystemExit("Invalid archive or revision")
    for name in z.namelist():
        if name.endswith("/"):
            continue
        rel = name.split("/", 1)[1]
        if z.read(name) != Path(rel).read_bytes():
            raise SystemExit(f"Source mismatch: {rel}")
    root = Path("plugins/repo-guard/skills/review-repo/scripts")
    modules = {p.relative_to(root).as_posix() for p in (root/"repo_guard").rglob("*.py")}
    if not modules or modules != {m for m in w.namelist() if m.endswith(".py")}:
        raise SystemExit("Wheel contents mismatch")
    for name in modules:
        if w.read(name) != (root/name).read_bytes():
            raise SystemExit(f"Wheel mismatch: {name}")
print("Verified", len(modules), "Python modules", sha)
PY
python3 -IB tests/qualification/prepare.py demo
cd demo
test "$(../env/bin/repo-guard --version)" = "Repo Guard $version"
../env/bin/repo-guard triage reports/retention.sarif
python3 -IB - "$version" <<'PY'
from pathlib import Path
import json, sys
folder, = Path(".git/repo-guard").glob("*/report")
data=json.loads((folder/"report.json").read_text())
row, = data["rows"]
if (row["rule"],row["status"],data["stamp"]["plugin"]) != ("DEMO-RETENTION","needs-review",sys.argv[1]) or data.get("panels"):
    raise SystemExit("Unexpected offline decision or version")
sarif=json.loads((folder/"results.sarif").read_text())
if sarif["runs"][0]["tool"]["driver"]["version"] != sys.argv[1]:
    raise SystemExit("SARIF version mismatch")
PY
# Exercise both sides of the gate and reject missing required evidence.
check_gate() {
    local expected=$1 folder=$2 result=0
    shift 2
    ../env/bin/repo-guard ci --require-reports --strict --output "$tmp/$folder" "$@" || result=$?
    test "$result" = "$expected"
    python3 -IB - "$expected" "$tmp/$folder/report.json" <<'PY'
import json, sys
if json.load(open(sys.argv[2]))["ci_result"]["exit_code"] != int(sys.argv[1]):
    raise SystemExit("Receipt and process disagree")
PY
}
check_gate 0 pass --fail-on high
check_gate 3 block --fail-on low
check_gate 2 absent --reports-dir missing
cd "$dest"
printf '%s\n' "$sha" > REVISION
sha256sum *.whl *.zip REVISION > SHA256SUMS.txt
sha256sum --check SHA256SUMS.txt
