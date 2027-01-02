"""Uji plugin di profil sementara pada runner Linux, macOS dan Windows."""

import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import zipfile

from prepare import prepare

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = Path("plugins/repo-guard")
VERSION = json.loads((ROOT / PLUGIN / "plugin.json").read_bytes())["version"]


def main(folder):
    home = folder / "home"
    home.mkdir()
    work = folder / "demo"
    prepare(work)
    (work / "staging.json").write_bytes(b'{"facts":{}}')
    src = folder / "src"
    codex = shutil.which("codex")
    if not codex:
        raise SystemExit("Codex CLI diperlukan")
    env = dict(os.environ, CODEX_HOME=str(home), PYTHONUTF8="1")
    env.pop("REPO_GUARD_HOME", None)

    def check(*argv, stdin=None):
        return subprocess.check_output(
            argv, cwd=work, env=env, input=stdin, encoding="utf8", timeout=90
        ).strip()

    print(
        platform.platform(),
        sys.version,
        check("git", "--version"),
        check(codex, "--version"),
    )
    check("git", "add", "staging.json")
    check(
        "git",
        "-c",
        "user.name=Demo",
        "-c",
        "user.email=demo@example.org",
        "commit",
        "-qm",
        "Deklarasi lokal",
    )
    archive = folder / "baseline.zip"
    subprocess.check_call(
        ["git", "archive", "v8.0.0", "-o", archive, ".agents", "plugins"], cwd=ROOT
    )
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(src)
    check(codex, "plugin", "marketplace", "add", src)
    original = saved = None
    for step, version in enumerate(("8.0.0", VERSION, "8.0.0", VERSION)):
        if step == 1:
            src.rename(folder / "previous")
            for part in (".agents", "plugins"):
                shutil.copytree(ROOT / part, src / part)
        if step == 2:
            src.rename(folder / "candidate")
            (folder / "previous").rename(src)
        if step == 3:
            home = folder / "clean"
            home.mkdir()
            env["CODEX_HOME"] = str(home)
            (folder / "candidate").rename(folder / "clean-src")
            check(codex, "plugin", "marketplace", "add", folder / "clean-src")
        check(codex, "plugin", "add", "repo-guard@rafael-tools")
        (plugin,) = json.loads(check(codex, "plugin", "list", "--json"))["installed"]
        assert (
            plugin["enabled"] and plugin["installed"] and plugin["version"] == version
        ), plugin
        script = (
            home
            / "plugins/cache/rafael-tools/repo-guard"
            / version
            / "skills/review-repo/scripts/guard.py"
        )

        def cli(*args, **kw):
            return check(sys.executable, "-IB", script, *args, **kw)

        assert cli("--version") == "Repo Guard " + version
        if version == VERSION:
            assert json.loads(
                cli("deployment-sources", "--approve", "staging.json")
            ) == {"staging.json": 7}
            assert (
                json.loads(cli("deployment-sources", "--revoke", "staging.json")) == {}
            )
            print("PASS persetujuan dan pencabutan sumber")
        if saved:
            assert saved.read_bytes() == original
            assert "DEMO-RETENTION" in cli("show", saved.parent.name)
        cli("triage", "reports")
        if step == 0:
            (saved,) = (work / ".git/repo-guard").glob("*/state.json")
            original = saved.read_bytes()
        assert "Detail" in cli("dashboard", "--menu", stdin="q\n")
        dest = folder / f"out-{step}"
        cli("export", "latest", dest)
        assert (
            json.loads((dest / "report.json").read_bytes())["rows"][0]["status"]
            == "needs-review"
        )
        assert json.loads((dest / "results.sarif").read_bytes())["version"] == "2.1.0"
        print("PASS", version, "installed enabled, triase, dashboard dan ekspor")
    assert not check("git", "status", "--porcelain")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        main(Path(tmp))
