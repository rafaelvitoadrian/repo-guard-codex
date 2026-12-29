"""GitHub outputs and exact-revision, sanitized handoff for the second job."""

import json
import os
from collections import Counter
from pathlib import Path

from . import runs
from .inputs import commit, digest, local
from .integration import comments
from .outcomes import effective
from .reports import save


def receipt(folder, code):
    path = Path(folder)
    report = path / "report.json"
    run = json.loads(report.read_text()) if report.is_file() else {}
    ok = (
        bool(run)
        and code == run.get("ci_result", {}).get("exit_code")
        and json.loads((path / "integrity.json").read_text()).get("status") == "passed"
    )
    approved = ok and code in (0, 3)
    rows = [
        r
        for r in run.get("rows", [])
        if r["id"] not in run.get("legacy", []) and r["status"] != "unsupported"
    ]
    counts = Counter(effective(r) for r in rows)
    result = {
        "verdict": "pass" if approved and not code else "fail",
        "skipped": str(bool(approved and not run.get("inputs"))).lower(),
        "findings": len(rows),
        "revision": run.get("rev", ""),
        "report_sha256": digest(report.read_bytes()) if approved else "",
        **{
            k: counts[k]
            for k in ("critical", "high", "medium", "low", "info", "unknown")
        },
    }
    if not path.is_dir():
        raise ValueError("No report directory")
    save(path / "receipt.json", result)
    result.update(
        receipt=str(path / "receipt.json"), report=str(report) if approved else ""
    )
    if os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            for key, value in result.items():
                print(f"{key}={value}", file=f)
    print(json.dumps(result))
    return code if ok else 2


def restore(folder, expected):
    raw = local(Path(folder) / "report.json")
    if not expected or digest(raw) != expected:
        raise ValueError("Handoff digest mismatch")
    run = json.loads(raw)
    if (
        run["rev"] != commit("HEAD")
        or run["stage"] != "complete"
        or run.get("patch")
        or run["ci_result"].get("incomplete", True)
        or not run["stamp"]["complete"]
    ):
        raise ValueError("Stale or incomplete handoff")
    run["inputs"] = [{"digest": v, "path": "CI"} for v in run["inputs"]]
    dest = runs.folder(run["id"])
    dest.mkdir(mode=0o700, parents=True)
    runs.checkpoint(run)
    return run


def reviewed_comments(key, number, publish):
    run = runs.read(key)
    if (
        not run["base"]
        or not run.get("ci_result")
        or run["ci_result"].get("incomplete")
    ):
        raise ValueError("Complete PR review required")
    run["rows"] = [
        r
        for r in run["rows"]
        if r["status"] == "verified" and r["id"] not in run.get("legacy", [])
    ]
    run["delta"] = {"added": [r["id"] for r in run["rows"]]}
    print(json.dumps(comments(run, number, publish, verified=True)))


def privacy(args):
    """Review only sanitized human-readable fields. Model output can only hide fields."""
    from . import broker, panel
    from .metadata import redact
    from .reports import export

    run = runs.read(args.run)
    doc = redact(runs.public(run))
    texts = []
    keys = {"impact", "recommendation", "evidence", "notes", "reason", "rule", "value"}

    def walk(value, hide=None, facts=False):
        if isinstance(value, list):
            for x in value:
                walk(x, hide)
        if isinstance(value, dict):
            for key, child in value.items():
                if isinstance(child, str) and (key in keys or facts):
                    if hide is None:
                        if child not in texts:
                            texts.append(child)
                    elif child in hide:
                        value[key] = "[REDACTED]"
                else:
                    walk(
                        child,
                        hide,
                        facts or key in {"facts", "requires", "patch_messages"},
                    )

    walk(doc)
    data = {"fields": {str(i): s for i, s in enumerate(texts)}}
    if len(json.dumps(data)) > 48000:
        raise ValueError("Review a smaller report")
    broker.configure(args)
    if not 10 <= args.timeout <= 900:
        raise ValueError("Invalid timeout")
    broker.reserve(args, run, data, 1)
    if not args.send:
        print(json.dumps(data, indent=2))
        return
    path = Path(args.output)
    if path.exists():
        raise ValueError("Use a new folder")
    if args.isolated:
        panel.sandbox.check()
    vote = panel.worker("privacy", "privacy", data, args, lambda _: None)
    if (
        vote.get("state") != "done"
        or not vote.get("session")
        or vote["verdict"] != "reviewed"
        or any(
            v.get("session") == vote["session"]
            for p in run.get("panels", [])
            for v in p["votes"]
        )
    ):
        raise ValueError("Independent privacy check incomplete")
    ids = json.loads(vote["evidence"])
    if not isinstance(ids, list) or any(
        type(i) is not int or not 0 <= i < len(texts) for i in ids
    ):
        raise ValueError("Invalid privacy decision")
    walk(doc, {texts[i] for i in ids})
    doc["privacy"] = {
        "session": vote["session"],
        "masked": len(set(ids)),
        "usage": vote.get("usage"),
    }
    path.mkdir(parents=True, mode=0o700)
    export(path, doc)
    print(path)


def reminders(once):
    import time

    from .inputs import git

    def refs():
        return dict(
            line.split(" ", 1)
            for line in git(
                "for-each-ref", "--format=%(refname) %(objectname)", "refs/remotes"
            )
            .decode()
            .splitlines()
        )

    previous = refs()
    while True:
        if not once:
            time.sleep(3)
        now = refs()
        if once or any(previous.get(ref) != sha for ref, sha in now.items()):
            print(
                "Repo Guard · Periksa perubahan pada branch dan laporan PR sebelum merge.",
                flush=True,
            )
        if once:
            return
        previous = now
