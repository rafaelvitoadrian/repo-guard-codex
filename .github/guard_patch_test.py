"""Optional GitHub Actions check. Run only after the sealed proposal has finished."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "plugins/repo-guard/skills/review-repo/scripts"))

from guard_policy import test_environment
from repo_guard import runs, sandbox, waves
from repo_guard.inputs import commit, digest, local


DISCOVER = """
import sys, unittest
suite = unittest.defaultTestLoader.discover(".")
if not suite.countTestCases():
    sys.exit(2)
result = unittest.TextTestRunner().run(suite)
if result.errors or len(result.skipped) == result.testsRun:
    sys.exit(2)
sys.exit(0 if result.wasSuccessful() else 1)
"""


def check(env):
    values = test_environment(env)
    if env.get("TRUSTED") != "true" or values is None:
        raise ValueError("Tes patch memerlukan izin dan profil tepercaya")
    run = runs.read("latest")
    if not run.get("patch"):
        print("Tidak ada patch untuk diuji")
        return
    if run["rev"] != commit("HEAD") or runs.bundle_status(run) in ("none", "stale"):
        raise ValueError("Patch atau revisi berubah")
    runs.require_approval(run)
    folder = Path(env["RUNNER_TEMP"]) / "patch-review"
    name = "ALL_SECURITY_FIXES.patch"
    raw = local(folder / "patches" / name)
    if digest(raw) != run["patch"]["files"][name]:
        raise ValueError("Paket tidak cocok dengan persetujuan")
    result = {"sha256": digest(raw), "profile": "unittest", "variables": sorted(values)}
    sandbox.check()
    for phase in ("before", "after"):
        with tempfile.TemporaryDirectory() as root:
            cwd = waves.checkout(Path(root), run["rev"])
            if phase == "after":
                subprocess.run(
                    ["git", "apply", "-"], cwd=cwd, input=raw, check=True, timeout=30
                )
            cmd = sandbox.sandbox(cwd)
            for key, value in values.items():
                cmd.extend(["--setenv", key, value])
            # Only the two exit codes and non-secret names may leave the sandbox.
            result[phase] = subprocess.run(
                cmd + ["/usr/bin/python3", "-B", "-c", DISCOVER],
                cwd=cwd,
                env={},
                timeout=120,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            ).returncode
    print("Tes patch", result["before"], "→", result["after"])
    if result["before"] not in (0, 1) or result["after"] != 0:
        raise ValueError("Tes patch gagal")
    (folder / "patch-test.json").write_text(json.dumps(result), encoding="utf-8")


if __name__ == "__main__":
    try:
        check(os.environ)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        raise SystemExit("Validasi tes patch gagal. Periksa konfigurasi dan isolasi.") from None
