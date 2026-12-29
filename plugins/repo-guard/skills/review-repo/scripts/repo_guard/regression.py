"""Opt-in tests of trusted project code in two fresh, disposable checkouts."""

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

from . import runs
from .inputs import digest, git, local


def regress(args):
    run = runs.read(args.run)
    if args.argv and args.argv[0] == "--":
        args.argv = args.argv[1:]
    if not args.argv or not 1 <= args.timeout <= 3600:
        raise ValueError("Supply timeout 1..3600 and a trusted test command after --")
    if runs.bundle_status(run) in {"none", "stale"}:
        raise ValueError("Validate the bundle first")
    patch = run["patch"]
    name = "ALL_SECURITY_FIXES.patch"
    raw = local(runs.folder(run["id"]) / "patches" / name)
    if digest(raw) != patch["files"][name]:
        raise ValueError("Stale patch")
    command = digest(json.dumps(args.argv).encode())
    result = {
        "command": command,
        "sha256": digest(raw),
        "before": None,
        "after": None,
        "started": time.time(),
    }
    patch.setdefault("regressions", []).append(result)
    patch.update(panel="needs-review", decision="pending")
    runs.checkpoint(run)
    source = git("rev-parse", "--show-toplevel").decode().strip()
    for stage in ("before", "after"):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp) / "project"
            env = {
                k: v
                for k, v in os.environ.items()
                if k in ("PATH", "LANG", "SYSTEMROOT", "WINDIR", "PATHEXT")
            }
            env.update(
                HOME=tmp,
                TMPDIR=tmp,
                TEMP=tmp,
                TMP=tmp,
                GIT_CONFIG_NOSYSTEM="1",
                GIT_TERMINAL_PROMPT="0",
            )
            subprocess.run(
                ["git", "clone", "-qn", "--no-local", "--", source, str(cwd)],
                env=env,
                cwd=tmp,
                check=True,
                timeout=120,
            )
            subprocess.run(
                ["git", "checkout", "-q", "--detach", run["rev"]],
                env=env,
                cwd=cwd,
                check=True,
                timeout=120,
            )
            subprocess.run(
                ["git", "remote", "remove", "origin"], env=env, cwd=cwd, check=True
            )
            if stage == "after":
                subprocess.run(
                    ["git", "apply", "-"], input=raw, env=env, cwd=cwd, check=True
                )
            try:
                status = subprocess.run(
                    args.argv,
                    env=env,
                    cwd=cwd,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=args.timeout,
                    check=False,
                ).returncode
            except subprocess.TimeoutExpired:
                status = "timeout"
            print(stage, status, flush=True)
            result[stage] = status
            result["elapsed_seconds"] = round(time.time() - result["started"], 3)
            runs.checkpoint(run)
    if (
        result["after"] != 0
        or result["before"] == "timeout"
        or runs.bundle_status(run) == "stale"
    ):
        return 2
    return 0
