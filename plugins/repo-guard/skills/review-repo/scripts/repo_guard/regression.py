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
    if args.isolated:
        from .sandbox import check

        check()
    parts = sorted(n for n in patch["files"] if n.startswith("SEC-"))
    status = 0
    if args.each:
        for i in range(len(parts)):
            if runs.stop_requested(run):
                return 130
            status = max(status, execute(run, args, parts[: i + 1]))
    if runs.stop_requested(run):
        return 130
    return max(status, execute(run, args, []))


def execute(run, args, parts):
    patch = run["patch"]
    name = "ALL_SECURITY_FIXES.patch"
    raw = local(runs.folder(run["id"]) / "patches" / name)
    if digest(raw) != patch["files"][name]:
        raise ValueError("Stale patch")
    command = digest(json.dumps(args.argv).encode())
    result = {
        "command": command,
        "part": parts[-1] if parts else name,
        "isolated": args.isolated,
        "check_behavior": args.behavior,
        "contracts": args.contract,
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
            apply = parts if stage == "after" else parts[:-1]
            if not parts and stage == "after":
                apply = [name]
            for filename in apply:
                diff = local(runs.folder(run["id"]) / "patches" / filename)
                if digest(diff) != patch["files"][filename]:
                    raise ValueError("Stale patch")
                subprocess.run(
                    ["git", "apply", "-"], input=diff, env=env, cwd=cwd, check=True
                )
            cmd = args.argv
            if args.trace_python and stage == "after":
                from .trace_lines import counts, instrument

                cmd, trace = instrument(args, cwd, diff)
            if args.isolated:
                import shutil

                from .sandbox import sandbox

                shutil.rmtree(cwd / ".git")
                cmd = sandbox(cwd) + cmd
            try:
                with (
                    tempfile.TemporaryFile() as output,
                    tempfile.TemporaryFile() as err,
                ):
                    result_proc = subprocess.run(
                        cmd,
                        env=env,
                        cwd=cwd,
                        stdin=subprocess.DEVNULL,
                        stdout=output if args.behavior else subprocess.DEVNULL,
                        stderr=err if args.behavior else subprocess.DEVNULL,
                        timeout=args.timeout,
                        check=False,
                    )
                    status = result_proc.returncode
                    if args.behavior:
                        import hashlib

                        from .inputs import safe_path

                        hashes = {}
                        for label, stream in (("stdout", output), ("stderr", err)):
                            stream.seek(0)
                            h = hashlib.sha256()
                            for chunk in iter(
                                lambda stream=stream: stream.read(65536), b""
                            ):
                                h.update(chunk)
                            hashes[label] = h.hexdigest()
                        for artifact_name in args.contract:
                            artifact = cwd / safe_path(artifact_name)
                            if cwd not in artifact.resolve().parents:
                                raise ValueError("Contract outside test directory")
                            hashes["file:" + artifact_name] = digest(local(artifact))
                        result[stage + "_output"] = hashes
            except subprocess.TimeoutExpired:
                status = "timeout"
            print(stage, status, flush=True)
            result[stage] = status
            if args.trace_python and stage == "after":
                result["line_coverage"] = counts(trace)
            if args.behavior and stage == "after":
                result["behavior"] = (
                    "same"
                    if result["before"] == status == 0
                    and result.get("before_output") == result.get("after_output")
                    else "changed"
                )
            result["elapsed_seconds"] = round(time.time() - result["started"], 3)
            runs.checkpoint(run)
    if (
        result["after"] != 0
        or result.get("behavior") == "changed"
        or result["before"] == "timeout"
        or runs.bundle_status(run) == "stale"
    ):
        return 2
    return 0
