"""Networkless triage coordinator on Linux. Only bounded text requests cross the broker."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from threading import Lock

from . import broker, evidence, runs, sandbox
from .inputs import commit, git, local


def memory_command(mib):
    if mib is None:
        return []
    if (
        not 128 <= mib <= 65536
        or not Path("/sys/fs/cgroup/cgroup.controllers").exists()
        or not shutil.which("systemd-run")
    ):
        raise ValueError(
            "Memory cap requires cgroup v2, systemd-run and 128..65536 MiB"
        )
    return [
        "systemd-run",
        "--user",
        "--scope",
        "--quiet",
        "-p",
        f"MemoryMax={mib}M",
        "--",
    ]


def launch(args):
    ci = args.command == "ci-review"
    draft = args.command == "draft"
    if ci or draft:
        if not args.send or (draft and args.test_json):
            raise ValueError("Use sealed API review without custom test commands")
        args.choose = args.pause_after = args.revisit = args.evidence_dir = (
            args.memory_mib
        ) = None
        args.ref = args.head if ci else "HEAD"
        if draft:
            from . import drafts

            original = runs.read(args.run)
            drafts.require_clean(
                drafts.selected(original, args.select), set(args.allow_file), original
            )
            if (
                original.get("patch")
                or original.get("sensitive")
                or original["rev"] != commit("HEAD")
            ):
                raise ValueError("Require unpatched HEAD")
            args.base = None
    if (
        not args.sealed
        or args.choose
        or args.pause_after
        or args.revisit
        or getattr(args, "connector_export", None)
        or args.evidence_dir
    ):
        raise ValueError(
            "Use --sealed with explicit reports, --doc, --scope and --source only"
        )
    if args.send:
        if (not args.source and not draft) or args.provider == "codex":
            raise ValueError(
                "Sealed transmission requires --source and an API provider"
            )
        broker.configure(args)
    paths = [] if ci or draft else evidence.triage_paths(args.reports)
    if len(paths) > 100:
        raise ValueError("Max 100 reports")
    root = runs.root()
    root.mkdir(parents=True, exist_ok=True)
    revision = commit(args.ref)
    base = commit(args.base) if args.base else None
    objects = Path(git("rev-parse", "--git-path", "objects").decode().strip()).resolve()
    fmt = git("rev-parse", "--show-object-format").decode().strip()
    with tempfile.TemporaryDirectory(dir="/dev/shm") as scratch:
        tmp = Path(scratch)
        if not any(
            line.split()[1:3] == ["/dev/shm", "tmpfs"]
            for line in Path("/proc/mounts").read_text().splitlines()
        ):
            raise ValueError("RAM scratch unavailable")
        out = tmp / "journal"
        out.mkdir()
        reports = []
        budget = 64 * 1024 * 1024
        for i, path in enumerate(paths):
            data = local(path)
            budget -= len(data)
            if budget < 0:
                raise ValueError("Report limit exceeded")
            name = f"input-{i}.json"
            (tmp / name).write_bytes(data)
            reports.append("/input/" + name)
        if (root / "context.json").is_file():
            (out / "context.json").write_bytes(local(root / "context.json"))
        cfg = dict(
            vars(args),
            reports=reports,
            ref=revision,
            base=base,
            sealed=False,
            sealed_child=True,
            openrouter=broker.is_openrouter(args),
            memory_mib=None,
            isolated=False,
            fresh=True,
        )
        if ci or draft:
            (tmp / "policy").write_bytes(local(args.evidence))
            cfg.update(evidence="/input/policy", head=revision)
            if ci:
                if Path(args.output).exists():
                    raise ValueError("Choose a fresh output")
                cfg.update(
                    output="/tmp/results",
                    prior_head=commit(args.prior_head) if args.prior_head else None,
                )
            else:
                (out / original["id"]).mkdir()
                runs.save(out / original["id"] / "state.json", original)
                cfg["run"] = original["id"]
        code = "import sys;sys.path.insert(0,'/app');from repo_guard.sealed import child;child()"
        cmd = (
            memory_command(args.memory_mib)
            + sandbox.sandbox()
            + [
                "--ro-bind",
                str(objects),
                "/objects",
                "--ro-bind",
                str(tmp),
                "/input",
                "--bind",
                str(out),
                "/journal",
                "/usr/bin/python3",
                "-ISB",
                "-c",
                code,
            ]
        )
        with subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
        ) as proc:
            try:
                print(json.dumps([cfg, fmt]), file=proc.stdin, flush=True)
                requests = 0
                while line := proc.stdout.readline(512000):
                    body = json.loads(line)
                    requests += 1
                    if (
                        not args.send
                        or requests > 500
                        or not isinstance(body, dict)
                        or "tools" in body
                        or body.get("service_tier")
                        != ("priority" if getattr(args, "fast", False) else None)
                        or body.get("model", args.model) != args.model
                        or body.get("max_tokens", body.get("max_completion_tokens"))
                        != args.max_output
                    ):
                        raise ValueError("Invalid relay request")
                    try:
                        raw = broker.exchange(
                            args.provider, args.model, body, args.timeout
                        )
                    except Exception:  # noqa: BLE001 - do not forward provider diagnostics
                        raw = "{}"
                    print(json.dumps(raw), file=proc.stdin, flush=True)
                result = proc.wait(timeout=30)
            finally:
                if proc.poll() is None:
                    proc.kill()
        states = list(out.glob("*/state.json"))
        if len(states) != 1:
            raise ValueError("Sealed session failed. No fallback.")
        run = json.loads(local(states[0]))
        if run["rev"] != revision or run["stage"] != "complete":
            raise ValueError("Incomplete sealed journal")
        from .lifecycle import footprint

        run["scope_check"] = footprint(run)
        dest = runs.folder(run["id"])
        if draft:
            if run["id"] != original["id"]:
                raise ValueError("Wrong session")
            if run.get("patch"):
                runs.require_approval(run)
                src = states[0].parent / "patches"
                if src.is_symlink() or runs.bundle_files(src) != run["patch"]["files"]:
                    raise ValueError("Invalid output")
                from .patches import check

                check(src, revision)
                with tempfile.TemporaryDirectory(dir=dest) as stage:
                    directory = Path(stage) / "patches"
                    directory.mkdir()
                    for name in runs.bundle_files(src):
                        (directory / name).write_bytes(local(src / name))
                    directory.rename(dest / "patches")
        else:
            dest.mkdir(mode=0o700)
        run["isolation"] = {
            "sealed": True,
            "scratch": "tmpfs",
            "memory_mib": args.memory_mib,
        }
        for source, path in zip(run["inputs"], paths):
            source["path"] = str(Path(path).absolute())
        runs.checkpoint(run)
        if run.get("progress"):
            from .monitor import render

            render(run, dest / "live.html")
        if ci:
            from .reports import export

            if run.get("ci_result", {}).get("exit_code") != result:
                raise ValueError("Incomplete CI decision")
            export(Path(args.output), runs.public(run))
        print(dest / "report")
        return result if result >= 0 else 2


def child():
    from argparse import Namespace

    from . import cli

    cfg, fmt = json.loads(sys.stdin.readline())
    output = sys.stdout
    sys.stdout = sys.stderr
    subprocess.run(["git", "init", "-q", "--object-format=" + fmt], check=True)
    os.environ["GIT_ALTERNATE_OBJECT_DIRECTORIES"] = "/objects"
    if cfg["command"] in ("ci-review", "draft"):
        subprocess.run(["git", "update-ref", "HEAD", cfg["head"]], check=True)
    runs.root = lambda: Path("/journal")
    lock = Lock()

    def relay(provider, model, body, timeout):
        with lock:
            print(json.dumps(body), file=output, flush=True)
            return json.loads(sys.stdin.readline())

    broker.exchange = relay
    raise SystemExit(cli.dispatch(None, Namespace(**cfg)))
