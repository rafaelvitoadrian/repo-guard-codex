"""Independent remediation of verified reports, then review of the composed diff."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import BoundedSemaphore, Event, Lock

from . import broker, drafts, panel, runs, sandbox, trace_lines
from .inputs import blob, commit, digest, git, local
from .metadata import redact
from .proposals import patch_text
from .quality import binding


def checkout(root, rev):
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(root),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
    }
    if os.getenv("GIT_ALTERNATE_OBJECT_DIRECTORIES"):
        env["GIT_ALTERNATE_OBJECT_DIRECTORIES"] = os.environ[
            "GIT_ALTERNATE_OBJECT_DIRECTORIES"
        ]
    cwd = root / "repo"
    store = Path(git("rev-parse", "--git-path", "objects").decode().strip()).resolve()
    fmt = git("rev-parse", "--show-object-format").decode().strip()
    subprocess.run(
        ["git", "init", "-q", "--object-format=" + fmt, str(cwd)],
        env=env,
        check=True,
        timeout=30,
    )
    env["GIT_ALTERNATE_OBJECT_DIRECTORIES"] = os.pathsep.join(
        filter(None, [str(store), env.get("GIT_ALTERNATE_OBJECT_DIRECTORIES")])
    )
    subprocess.run(
        ["git", "checkout", "-q", "--detach", rev],
        cwd=cwd,
        env=env,
        check=True,
        timeout=120,
    )
    shutil.rmtree(cwd / ".git")
    return cwd


def test(rev, argv, diff, timeout):
    if not argv:
        return {"status": "not run"}
    result = {"command": digest(json.dumps(argv).encode()), "status": "tested"}
    for phase in ("before", "after"):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = checkout(Path(tmp), rev)
            cmd = argv
            meta = None
            if phase == "after":
                subprocess.run(
                    ["git", "apply", "-"],
                    input=diff.encode(),
                    cwd=cwd,
                    check=True,
                    timeout=30,
                )
                if (
                    len(argv) > 2
                    and argv[1] == "-m"
                    and re.fullmatch(r"python(?:3(?:\.\d+)?)?", Path(argv[0]).name)
                ):
                    cmd, meta = trace_lines.instrument(
                        Namespace(argv=argv, isolated=True), cwd, diff.encode()
                    )
            result[phase] = subprocess.run(
                sandbox.sandbox(cwd) + cmd,
                check=False,
                env={},
                timeout=timeout,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            ).returncode
            if phase == "after":
                result["coverage"] = trace_lines.counts(meta)
    return result


class Ledger:
    def __init__(self, args, run):
        self.lock = Lock()
        self.stopped = Event()
        self.slots = BoundedSemaphore(args.agents)
        self.args = args
        self.total = 0
        self.run = dict(
            run,
            panels=list(run.get("panels", [])),
            attempts=list(run.get("attempts", [])),
        )

        votes = [v for p in self.run.get("panels", []) for v in p["votes"]]
        history = votes + [a for a in self.run["attempts"] if a["source"] == "model"]
        history.extend(self.run.get("privacy_checks", []))
        self.past = sum(broker.token_count(v) or 0 for v in history) + sum(
            v.get("unconfirmed_reservation", 0) for v in votes if not v.get("reused")
        )

    def take(self, data, count=1):
        with self.lock:
            estimate = broker.reserve(self.args, self.run, data, count)
            if self.args.budget is not None:
                if self.past + self.total + estimate > self.args.budget:
                    self.stopped.set()
                    raise ValueError("Wave budget exceeded")
            self.total += estimate
            return estimate // count

    def invoke(self, role, kind, data, args, notify, reserved):
        # Pemanggil memegang satu slot sampai keputusan penghentian tercatat.
        if self.stopped.is_set():
            return dict(
                actor=role,
                state="cancelled",
                verdict="needs-review",
                evidence="Antrean dihentikan sebelum pengiriman",
                usage={"input_tokens": 0, "output_tokens": 0},
            )
        try:
            vote = panel.worker(role, kind, data, args, notify)
        except broker.Rejected as exc:
            vote = dict(
                actor=role,
                state="failed",
                verdict="needs-review",
                provider_error=exc.category,
                evidence="Penyedia menolak permintaan",
            )
        except Exception:
            self.stopped.set()
            raise
        if vote.get("provider_error"):
            self.stopped.set()
        if args.budget is not None:
            reported = broker.token_count(vote)
            with self.lock:
                if reported is None:
                    self.stopped.set()
                else:
                    self.total += reported - reserved
                    if self.past + self.total > args.budget:
                        self.stopped.set()
        return vote


def review(args, run, target, diff, items, context, result, ledger):
    data = redact(
        {
            "diff": diff,
            "findings": [
                {k: r.get(k) for k in ("rule", "path", "line", "conditions")}
                for r in items
            ],
            "regressions": [result],
            "context": context,
            "policy": local(args.evidence).decode(),
            "revision": run["rev"],
        }
    )
    if len(json.dumps(data)) > 48000:
        raise ValueError("Patch evidence too large")
    reserved = ledger.take(data, 3)
    start = time.time()

    def rate(role):
        with ledger.slots:
            return ledger.invoke(role, "patch", data, args, lambda _: None, reserved)

    with ThreadPoolExecutor(max_workers=min(3, args.agents)) as reviewers:
        votes = list(reviewers.map(rate, panel.ROLES["patch"]))
    outcome = panel.vote_result("patch", votes)
    if result.get("after", 0) != 0:
        outcome = "reject"
    p = {
        "kind": "patch",
        "target": target,
        "votes": votes,
        "started": start,
        "finished": time.time(),
        "result": outcome,
        "provider": args.provider,
        "model": args.model,
        "isolated": args.isolated,
        "diff_sha256": digest(diff.encode()),
        "test": result,
        "timeline": [],
    }
    if getattr(args, "input_rate", None) is not None:
        p["rates"] = [args.input_rate, args.output_rate]
    broker.account(p)
    return p


def unit(args, run, row, extra, files, argv, ledger):
    fid = row["id"]
    attempts = []
    panels = []
    reasons = None
    for n in range(1, 3 if args.revise else 2):
        if ledger.stopped.is_set() or runs.stop_requested(run):
            break
        item = {
            "id": fid,
            "source": "model",
            "attempt": n + sum(x["id"] == fid for x in run.get("attempts", [])),
            "revision": run["rev"],
            "state": "started",
        }
        attempts.append(item)
        try:
            with tempfile.TemporaryDirectory(prefix="rg-unit-") as tmp:
                cwd = checkout(Path(tmp), run["rev"])
                names = sorted(extra | {row["path"]})
                before = {}
                for path in names:
                    if (
                        path not in files
                        or files[path][1] > 48000
                        or re.search(
                            r"(?i)(^|/)(\.env.*|id_rsa|.*\.(key|pem|pfx|p12))$", path
                        )
                    ):
                        raise ValueError("Unavailable or sensitive path")
                    content = local(cwd / path)
                    if content != blob(files[path]) or b"\0" in content:
                        raise ValueError("Checkout mismatch")
                    before[path] = content.decode()
                private = dict(run, input_flags=[])
                with ledger.slots:
                    if ledger.stopped.is_set():
                        attempts.pop()
                        break
                    edits = drafts.request(
                        private, args, row, before, reasons, item, ledger
                    )
                item["flags"] = private["input_flags"]
                after = drafts.apply_edits(before, edits)
                paths = [p for p in names if before[p] != after[p]]
                if row["path"] not in paths:
                    raise ValueError("Finding path unchanged")
                diff = "".join(patch_text(p, before[p], after[p]) for p in paths)
                if redact(diff) != diff or "[REDACTED]" in diff:
                    raise ValueError("Sensitive proposal")
                subprocess.run(
                    ["git", "apply", "-"],
                    input=diff.encode(),
                    cwd=cwd,
                    check=True,
                    timeout=30,
                )
                context = {p: local(cwd / p).decode() for p in names}
                if context != after:
                    raise ValueError("Application mismatch")
                result = test(run["rev"], argv, diff, args.timeout)
                coverage = result.get("coverage", {})
                note = (
                    "unmeasured"
                    if not coverage.get("added")
                    else f"{coverage['executed']}/{coverage['added']}"
                )
                header = (
                    f"Repo-Guard: {fid}\nRevision: {run['rev']}\nAttempt: {item['attempt']}\n"
                    f"Confidence: {row['confidence']}\nTests: {result['status']}\nCoverage: {note}\nWarning: check working tree before applying\n\n"
                )
                raw = header + diff
                item.update(paths=paths, test=result, sha256=digest(raw.encode()))
                p = review(
                    args, run, "patch:" + fid, raw, [row], context, result, ledger
                )
                panels.append(p)
                if item.get("session") in {v.get("session") for v in p["votes"]}:
                    raise ValueError("Non-independent author")
                if p["result"] == "approve":
                    item["state"] = "validated"
                    return attempts, panels, raw
                item["state"] = "rejected"
                item["reason"] = (
                    "Regression failed"
                    if result.get("after", 0)
                    else "Panel incomplete"
                    if p["result"] != "reject"
                    else "Review declined"
                )
                reasons = [
                    v["evidence"] for v in p["votes"] if v["verdict"] != "approve"
                ]
                if result.get("after", 0) != 0:
                    reasons.append("Regression failed")
                if p["result"] != "reject":
                    break
        except Exception as exc:  # noqa: BLE001 - isolate each unit and keep provider diagnostics private
            item.update(
                state="failed",
                reason=redact(str(exc))
                if type(exc) is ValueError
                else "Unit unavailable",
            )
            break
    return attempts, panels, None


def build(args, run, rows, extra, files):
    if not 1 <= args.agents <= 16:
        raise ValueError("Choose 1..16 agents")
    argv = json.loads(args.test_json) if args.test_json else None
    if args.test_json and (
        not isinstance(argv, list)
        or not argv
        or not all(isinstance(s, str) and s for s in argv)
    ):
        raise ValueError("Expected nonempty test argv")
    if args.isolated or argv:
        sandbox.check()
    ledger = Ledger(args, run)
    accepted = {}
    cases = list(rows.values())
    with ThreadPoolExecutor(max_workers=min(4, args.agents)) as pool:
        for start in range(0, len(cases), 4):
            jobs = [
                (r, pool.submit(unit, args, run, r, extra, files, argv, ledger))
                for r in cases[start : start + 4]
            ]
            results = [(row, job.result()) for row, job in jobs]
            for row, (attempts, panels, raw) in results:
                fid = row["id"]
                run.setdefault("attempts", []).extend(attempts)
                run.setdefault("panels", []).extend(panels)
                if raw:
                    accepted[fid] = raw
                else:
                    run.setdefault("patch_messages", {})[fid] = (
                        attempts[-1].get("reason", "Panel declined")
                        if attempts
                        else "Cancelled"
                    )
            runs.checkpoint(run)
            if runs.stop_requested(run):
                return 130
            if ledger.stopped.is_set():
                return 2
    if not accepted:
        return 3
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cwd = checkout(root, run["rev"])
        selected = []
        changed = set()
        for fid, raw in accepted.items():
            if subprocess.run(
                ["git", "apply", "-"],
                input=raw.encode(),
                cwd=cwd,
                check=False,
                stderr=subprocess.DEVNULL,
            ).returncode:
                run.setdefault("patch_messages", {})[fid] = (
                    "Overlapping changes, review separately"
                )
                continue
            selected.append(fid)
            changed.update(
                next(a["paths"] for a in reversed(run["attempts"]) if a["id"] == fid)
            )
            (root / f"SEC-{len(selected):03}.patch").write_bytes(raw.encode())
        if not selected:
            runs.checkpoint(run)
            return 3
        full = "".join(
            patch_text(p, blob(files[p]).decode(), local(cwd / p).decode())
            for p in sorted(changed)
        )
        tests = test(run["rev"], argv, full, args.timeout)
        combined = review(
            args,
            run,
            "patch",
            full,
            [rows[k] for k in selected],
            {name: local(cwd / name).decode() for name in sorted(changed)},
            tests,
            ledger,
        )
        run["panels"].append(combined)
        authors = {a.get("session") for a in run["attempts"] if a.get("session")}
        if any(
            v.get("session") in authors
            for p in run["panels"]
            if p["kind"] == "patch"
            for v in p["votes"]
        ):
            combined["result"] = "needs-review"
        runs.checkpoint(run)
        if (
            ledger.stopped.is_set()
            or combined["result"] != "approve"
            or commit("HEAD") != args.patch_head
        ):
            for fid in selected:
                run.setdefault("patch_messages", {})[fid] = (
                    "Stale HEAD"
                    if commit("HEAD") != args.patch_head
                    else "Combined diff declined or not fully reviewed"
                )
            runs.checkpoint(run)
            return 3
        if not getattr(args, "sealed_child", False):
            drafts.require_clean(rows, extra, run)
        (root / "ALL_SECURITY_FIXES.patch").write_bytes(full.encode())
        run = runs.attach(run["id"], root, selected)
    p = run["patch"]
    p.update(require_parts=True, panel="approve", parts={}, automatic_tests=tests)
    for target in ["patch:" + k for k in selected] + ["patch"]:
        vote = next(v for v in reversed(run["panels"]) if v["target"] == target)
        name = (
            "ALL_SECURITY_FIXES.patch"
            if target == "patch"
            else f"SEC-{selected.index(target[6:]) + 1:03}.patch"
        )
        if vote["diff_sha256"] != p["files"][name]:
            raise ValueError("Patch changed")
        vote["binding"] = binding(run)
        if target != "patch":
            p["parts"][target[6:]] = {"result": "approve", "binding": binding(run)}
    runs.require_approval(run)
    runs.checkpoint(run)
    print(runs.folder(run["id"]) / "patches")
    return 0 if len(selected) == len(rows) else 3
