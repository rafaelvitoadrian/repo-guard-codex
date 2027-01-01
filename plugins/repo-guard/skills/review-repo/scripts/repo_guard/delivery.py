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
        and (manifest := json.loads((path / "integrity.json").read_text())).get(
            "status"
        )
        == "passed"
        and manifest["sha256"].get("report.json") == digest(report.read_bytes())
    )
    approved = ok and code in (0, 3)
    publishable = approved and not run.get("sensitive") and bool(run.get("inputs"))
    rows = [
        r
        for r in run.get("rows", [])
        if r["id"] not in run.get("legacy", []) and r["status"] != "unsupported"
    ]
    counts = Counter(effective(r) for r in rows)
    result = {
        "verdict": "skipped"
        if approved and not run.get("inputs") and not code
        else "pass"
        if approved and not code
        else "fail",
        "withheld": str(bool(run.get("sensitive"))).lower(),
        "skipped": str(bool(approved and not run.get("inputs") and not code)).lower(),
        "findings": len(rows),
        "revision": run.get("rev", ""),
        "report_sha256": digest(report.read_bytes()) if publishable else "",
        **{
            k: counts[k]
            for k in ("critical", "high", "medium", "low", "info", "unknown")
        },
    }
    if not path.is_dir():
        raise ValueError("No report directory")
    save(path / "receipt.json", result)
    result.update(
        receipt=str(path / "receipt.json"), report=str(report) if publishable else ""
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
        or run.get("sensitive")
        or run["ci_result"].get("incomplete", True)
        or not run["stamp"]["complete"]
    ):
        raise ValueError("Stale or incomplete handoff")
    run["inputs"] = [{"digest": v, "path": "CI"} for v in run["inputs"]]
    dest = runs.folder(run["id"])
    dest.mkdir(mode=0o700, parents=True)
    runs.checkpoint(run)
    return run


def reviewed_comments(key, number, publish, synthetic=False):
    run = runs.read(key)
    if (
        not run["base"]
        or not run.get("ci_result")
        or run["ci_result"].get("incomplete")
    ):
        raise ValueError("Complete PR review required")
    run["synthetic"] = synthetic
    run["feedback_counts"] = Counter(r["status"] for r in run["rows"])
    run["rows"] = [
        r
        for r in run["rows"]
        if r["status"] == "verified" and r["id"] not in run.get("legacy", [])
    ]
    if "delta" not in run:
        raise ValueError("Missing PR comparison")
    print(json.dumps(comments(run, number, publish, verified=True)))


def privacy(args):
    """Review only sanitized human-readable fields. Model output can only hide fields."""
    from . import broker, panel
    from .metadata import redact
    from .reports import export

    from .sources import check_current

    run = runs.read(args.run)
    check_current(run)
    if run.get("mode") == "standalone":
        raise ValueError("Standalone triage permits offline metadata export only")
    if run.get("sensitive"):
        raise ValueError("Sensitive report requires local review")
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
    from .model_policy import expense

    doc["privacy"] = {
        "session": vote["session"],
        "masked": len(set(ids)),
        "usage": vote.get("usage"),
        "actual_usd": vote.get("actual_usd"),
        "estimated_usd": expense(args, vote.get("usage")),
    }
    path.mkdir(parents=True, mode=0o700)
    export(path, doc)
    with runs.writer(run["id"]):
        latest = runs.read(run["id"])
        latest.setdefault("privacy_checks", []).append(
            dict(doc["privacy"], state="done")
        )
        # Keep the original report and all approvals unchanged.
        save(runs.folder(run["id"]) / "state.json", latest)
    print(path)


def mark_reminder(event_id):
    """Klaim satu perubahan secara atomik, termasuk penanda dari v8."""
    directory = runs.root() / "reminders"
    if directory.is_symlink() or directory.resolve() != directory.absolute():
        raise ValueError("Expected private reminder directory")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if any(
        (directory / digest((kind + " " + event_id).encode())).exists()
        for kind in ("push", "pr")
    ):
        return False
    try:
        (directory / digest(("change " + event_id).encode())).touch(exist_ok=False)
    except FileExistsError:
        return False
    return True


def reminders(once, event=None, event_id=None):
    import time

    if os.getenv("REPO_GUARD_REMIND", "on").lower() in ("off", "0", "false"):
        return
    if event:
        if event == "fetch":
            return
        if not event_id or len(event_id) > 256:
            raise ValueError("Provide a unique --event-id")
        if not mark_reminder(event_id):
            return
        print("Repo Guard · " + event + " · Periksa laporan sebelum merge.")
        return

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
        if once:
            print(
                "Repo Guard · Periksa perubahan pada branch dan laporan PR sebelum merge.",
                flush=True,
            )
            return
        for ref, sha in now.items():
            if (
                previous.get(ref) != sha
                and git("reflog", "show", "-1", "--format=%gs", ref).strip()
                == b"update by push"
            ):
                from argparse import Namespace
                from .lifecycle import preferences

                if preferences(Namespace(command="remind")):
                    reminders(False, "push", sha)
        previous = now


def checked_sarif(args):
    """Recreate SARIF only from the upstream job's authenticated, complete report."""
    from .lifecycle import classify
    from .metadata import SECRET, redact, sarif
    from .outcomes import completeness, verified

    raw = local(Path(args.folder) / "report.json")
    if not args.expected or digest(raw) != args.expected:
        raise ValueError("Report digest mismatch")
    run = json.loads(raw)
    check = run.get("scope_check", {})
    result = run.get("ci_result", {})
    if (
        not run["inputs"]
        or run["rev"] != commit("HEAD")
        or run["stage"] != "complete"
        or run["base"]
        or run.get("sensitive")
        or classify(run)
        or result.get("exit_code") not in (0, 3)
        or run.get("legacy")
        or check.get("sparse")
        or check.get("excluded")
        or check.get("unlocated")
        or check.get("entries") != len(run["rows"])
        or check.get("input_count") != len(run["inputs"])
        or args.panel != (run.get("mode") == "panel")
    ):
        raise ValueError("Stale, sensitive, partial or mismatched SARIF source")
    if args.panel:
        health = completeness(run)
        if (
            result.get("incomplete", True)
            or not run["stamp"]["complete"]
            or health["incomplete"]
            or health["panels"] != len(run["rows"])
            or result["required"] != len(run["rows"])
            or any(r["status"] not in ("verified", "unsupported") for r in run["rows"])
        ):
            raise ValueError("Incomplete decision set")
        run["rows"] = list(verified(run))
    doc = sarif(run)
    if redact(doc) != doc or SECRET.search(json.dumps(doc).replace("[REDACTED]", "")):
        raise ValueError("Unsuitable for publication")
    save(Path(args.output), doc)
