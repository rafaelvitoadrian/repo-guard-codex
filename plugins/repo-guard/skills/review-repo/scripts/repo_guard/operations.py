"""User-facing setup, session stream and explicit GitHub report import."""

import importlib.util
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import runs, sandbox
from .inputs import commit
from .metadata import redact
from .reports import save, write


def doctor(args):
    missing = []
    for name in ("git", "codex", "gh", "bwrap", "aws", "gcloud", "az"):
        available = shutil.which(name) is not None
        if not available and name == "git":
            missing.append(name)
        print(name, "OK" if available else "unavailable")
    for name in ("cvss", "boto3"):
        print(name, "OK" if importlib.util.find_spec(name) else "optional, unavailable")
    print("Python", sys.version.split()[0])
    if args.sandbox:
        sandbox.check()
    if missing or sys.version_info < (3, 9):
        return 2
    return 0


def install(args):
    if os.name != "posix":
        raise ValueError("Install the Python package on Windows")
    directory = Path(args.bin_dir).expanduser().resolve()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "repo-guard"
    # Bind to this exact installed package, never import from a project checkout.
    base = Path(__file__).resolve().parents[1]
    boot = f"import sys; sys.path.insert(0,{str(base)!r}); from repo_guard.cli import main; raise SystemExit(main())"
    marker = "# Repo Guard managed launcher"
    if path.is_symlink() or (
        path.exists() and marker not in path.read_text().splitlines()[:2]
    ):
        raise ValueError("Existing executable is not a managed launcher")
    wrapper = f'#!/bin/sh\n{marker}\nexec {shlex.quote(sys.executable)} -IB -c {shlex.quote(boot)} "$@"\n'
    write(path, wrapper)
    path.chmod(0o755)
    subprocess.run([str(path), "--version"], check=True)
    print(path)


def session(args):
    if not 0 <= args.seconds <= 300:
        raise ValueError("Choose 0..300 seconds, 0 follows until interrupted")
    end = time.monotonic() + args.seconds
    last = None
    while True:
        run = runs.read(args.run, False)
        events = run.get("panels", [])
        current = events[-1] if events else {}
        view = {
            "run": run["id"],
            "stage": run["stage"],
            "progress": run.get("progress"),
            "activity": [
                {
                    "target": p["target"],
                    "source": p.get("read"),
                    "agents": [[v["actor"], v["state"]] for v in p["votes"]],
                }
                for p in events
                if p["result"] == "running"
            ],
            "coverage": run.get("coverage"),
            "component": current.get("component"),
            "target": current.get("target"),
            "result": current.get("result"),
            "agents": [
                [v["actor"], v["state"], v.get("verdict")]
                for v in current.get("votes", [])
            ],
            "patch": run.get("patch", {}).get("decision"),
        }
        if view != last:
            print(json.dumps(redact(view)), flush=True)
            last = view
        if (args.seconds and time.monotonic() >= end) or not args.follow:
            break
        time.sleep(0.5)


def hosted(args):
    """Read only open GitHub Code Scanning metadata for this repo."""
    if getattr(args, "sarif", None):
        return exported_findings(args)
    if args.onboard:
        print(
            "GitHub → Settings → Advanced Security → Code scanning → Set up. Enable CodeQL or upload results.sarif. Grant read access to security events, then use repo-guard hosted --status."
        )
        return
    if args.alert is not None or args.status:
        if args.alert is not None and args.alert <= 0:
            raise ValueError("Positive alert ID required")
        endpoint = f"alerts/{args.alert}" if args.alert else "analyses?per_page=1"
        query = (
            "{number,state,rule:.rule.id,severity:.rule.security_severity_level,url:.html_url,revision:.most_recent_instance.commit_sha,location:.most_recent_instance.location}"
            if args.alert
            else ".[]|{revision:.commit_sha,tool:.tool.name,created_at,results_count,error}"
        )
        raw = subprocess.check_output(
            [
                "gh",
                "api",
                "repos/{owner}/{repo}/code-scanning/" + endpoint,
                "--jq",
                query,
            ],
            timeout=45,
            stderr=subprocess.DEVNULL,
        )
        print(
            json.dumps(
                redact(json.loads(raw)) if raw.strip() else {"status": "no analyses"},
                indent=2,
            )
        )
        return
    if args.import_report and args.latest_commit is None:
        raise ValueError("Select --latest-commit for import")
    cmd = [
        "gh",
        "api",
        "--paginate",
        "repos/{owner}/{repo}/code-scanning/alerts?state=open&per_page=100",
        "--jq",
        ".[] | [.number,.rule.id,.rule.security_severity_level,.most_recent_instance.commit_sha,.most_recent_instance.location.path,.most_recent_instance.location.start_line] | @json",
    ]
    raw = subprocess.check_output(cmd, timeout=90, stderr=subprocess.DEVNULL)
    target = commit(args.latest_commit) if args.latest_commit else None
    entries = []
    for line in raw.splitlines():
        number, rule, level, rev, path, n = json.loads(line)
        if target and target != rev:
            continue
        print(json.dumps(redact([number, rule, level, rev, path, n])))
        entries.append(
            {
                "rule": rule,
                "path": path,
                "line": n,
                "severity": level or "unknown",
                "fingerprint": "github-alert-" + str(number),
            }
        )
    if args.import_report:
        if not entries:
            raise ValueError("No open alerts at selected SHA")
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "alerts.json"
            save(data, entries)
            runs.start([data], target, None, "deep")
    print(len(entries), "open alerts")


def exported_findings(args):
    """Provide an offline summary, or import a revision-matched SARIF snapshot."""
    import re
    from collections import Counter
    from contextlib import redirect_stdout
    from io import StringIO

    from .inputs import clean, digest, local, parse

    raw = local(args.sarif)
    doc = json.loads(raw)
    if (
        doc.get("version") != "2.1.0"
        or not isinstance(doc.get("runs"), list)
        or not doc["runs"]
    ):
        raise ValueError("Expected a SARIF 2.1.0 export")
    rows = parse(raw, "snapshot")
    target = commit(args.latest_commit) if args.latest_commit else None
    if args.import_report and not target:
        raise ValueError("Choose --latest-commit for a revision-bound import")
    tools = set()
    for item in doc["runs"]:
        tools.add(redact(clean(item["tool"]["driver"]["name"])))
        if target:
            refs = item.get("versionControlProvenance")
            if (
                not isinstance(refs, list)
                or not refs
                or any(
                    not isinstance(ref, dict)
                    or not isinstance(ref.get("revisionId"), str)
                    or not re.fullmatch(
                        r"[0-9A-Fa-f]{40}|[0-9A-Fa-f]{64}", ref["revisionId"]
                    )
                    or ref["revisionId"].lower() != target
                    for ref in refs
                )
            ):
                raise ValueError(
                    "All SARIF runs must declare the selected full revision"
                )
    summary = {
        "source": "local-sarif",
        "authenticated": False,
        "reported_tools": sorted(tools),
        "revision_matched": target,
        "sha256": digest(raw),
        "entries": len(rows),
        "severity": dict(Counter(row["severity"] for row in rows)),
    }
    if args.import_report:
        with tempfile.TemporaryDirectory() as td, redirect_stdout(StringIO()):
            snapshot = Path(td) / "snapshot.sarif"
            snapshot.write_bytes(raw)
            run = runs.start([snapshot], target, None, "deep")
            with runs.writer(run["id"]):
                run["source_snapshot"] = dict(summary)
                runs.checkpoint(run)
            summary["run"] = run["id"]
    print(json.dumps(summary, indent=2))
