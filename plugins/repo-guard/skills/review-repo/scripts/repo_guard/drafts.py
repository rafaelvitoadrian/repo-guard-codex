"""Bounded text transformations for verified findings. No direct worktree writes."""

import json
import re
import subprocess
import tempfile
from pathlib import Path

from . import broker, panel, runs
from .inputs import blob, commit, digest, local, safe_path, tree
from .metadata import redact
from .outcomes import effective
from .proposals import patch_text


def selected(run, selector):
    rows = {
        r["id"]: r
        for r in run["rows"]
        if r["status"] == "verified" and not r.get("conflicts")
    }
    if selector == "high":
        rows = {k: r for k, r in rows.items() if effective(r) in ("critical", "high")}
    elif selector != "all":
        ids = selector.split(",")
        if not set(ids) <= rows.keys():
            raise ValueError("Expected verified IDs")
        rows = {k: rows[k] for k in ids}
    if not rows or len(rows) > 100:
        raise ValueError("Select 1..100 verified findings")
    return rows


def compatible(run, rows, extra):
    head = commit("HEAD")
    files = tree(run["rev"])
    if head != run["rev"] and run.get("mode") == "triage" and run.get("dirty"):
        raise ValueError("Review current HEAD first")
    if head != run["rev"]:
        now = tree(head)
        keys = (
            set(extra)
            | set(run.get("scope", {}).get("documents", {}))
            | {r["path"] for r in rows.values()}
        )
        if subprocess.run(
            ["git", "merge-base", "--is-ancestor", run["rev"], head], check=False
        ).returncode or any(k not in files or files[k] != now.get(k) for k in keys):
            run.setdefault("patch_messages", {}).update(
                dict.fromkeys(rows, "HEAD berubah. Ulangi review.")
            )
            runs.checkpoint(run)
            raise ValueError("Stale report. Review current HEAD first")
    return files


def apply_edits(files, edits):
    if not isinstance(edits, list) or not 1 <= len(edits) <= 50:
        raise ValueError("Expected 1..50 exact edits")
    result = dict(files)
    for e in edits:
        if not isinstance(e, dict) or set(e) != {"path", "before", "after"}:
            raise ValueError("Invalid edit format")
        path, before, after = e["path"], e["before"], e["after"]
        if (
            not all(isinstance(s, str) for s in (path, before, after))
            or path not in files
            or not before
            or result[path].count(before) != 1
        ):
            raise ValueError("Unexpected path or ambiguous context")
        result[path] = result[path].replace(before, after, 1)
        if len(result[path].encode()) > 2**21:
            raise ValueError("Result too large")
    return result


def request(run, args, row, files, feedback, attempt, ledger=None):
    data = {
        "files": files,
        "rule": row["rule"],
        "line": row["line"],
        "path": row["path"],
        "context": run.get("context", {}),
        "feedback": feedback,
        "justification": [v.get("evidence") for v in row["reviews"]],
        "policy": local(args.evidence).decode(),
    }
    from .provenance import audit

    for name, text in files.items():
        audit(run, name, text)
    audit(run, "patch-policy", data["policy"])
    if len(json.dumps(data)) > 48000 or redact(data) != data:
        raise ValueError("Reduce input or remove credentials before drafting")
    broker.configure(args)
    if not 10 <= args.timeout <= 900:
        raise ValueError("Invalid timeout")
    if ledger:
        reserved = ledger.take(data)
    else:
        broker.reserve(args, run, data, 1)
    if not args.send:
        print(json.dumps(data, indent=2))
        return
    if args.isolated:
        panel.sandbox.check()
    try:
        params = (
            "author",
            "draft",
            data,
            args,
            lambda phase: print("draft", row["id"], phase, flush=True),
        )
        vote = ledger.invoke(*params, reserved) if ledger else panel.worker(*params)
    except Exception as exc:
        raise ValueError("Draft provider unavailable") from exc
    from .model_policy import expense

    attempt.update(
        usage=vote.get("usage"),
        actual_usd=vote.get("actual_usd"),
        estimated_usd=expense(args, vote.get("usage")),
        session=vote.get("session"),
        model=args.model,
        provider=args.provider,
    )
    if vote.get("provider_error"):
        attempt["provider_error"] = vote["provider_error"]
    if (
        vote["state"] != "done"
        or vote["verdict"] != "propose"
        or "[REDACTED]" in vote["evidence"]
    ):
        raise ValueError("No valid proposal")
    return json.loads(vote["evidence"])


def require_clean(rows, extra, run=None):
    paths = sorted(extra | {r["path"] for r in rows.values()})
    if run:
        changed = set(run.get("dirty_files", []))
        if any(digest(path.encode()) in changed for path in paths):
            raise ValueError(
                "Selected files were dirty at review time. Repeat the review at clean HEAD."
            )
    if subprocess.run(
        [
            "git",
            "--literal-pathspecs",
            "diff",
            "--quiet",
            "--no-ext-diff",
            "--no-textconv",
            "HEAD",
            "--",
            *paths,
        ],
        check=False,
    ).returncode:
        raise ValueError("Commit or restore changes to selected files before drafting")


def build(args):
    run = runs.read(args.run)
    if run.get("patch"):
        raise ValueError("Bundle already attached")
    rows = selected(run, getattr(args, "select", "all"))
    extra = {safe_path(p) for p in getattr(args, "allow_file", [])}
    if len(extra) > 8:
        raise ValueError("Select up to 8 additional files")
    files = compatible(run, rows, extra)
    auto = getattr(args, "command", None) == "draft"
    if (auto or args.edits) and not getattr(args, "sealed_child", False):
        require_clean(rows, extra, run)
        if run.get("mode") == "triage" and commit("HEAD") != run["rev"]:
            raise ValueError("Re-run triage at HEAD before drafting changes")
        if run.get("sensitive"):
            raise ValueError(
                "Credential-related report. Withhold patches and use private remediation."
            )
    if auto and args.send:
        from . import waves

        args.patch_head = commit("HEAD")
        return waves.build(args, run, rows, extra, files)
    if not auto and not args.edits:
        for fid, r in rows.items():
            print(fid, redact(r["path"]), fid + ".txt")
        return
    if not auto:
        root = Path(args.edits)
        if not root.is_dir() or root.is_symlink():
            raise ValueError("Expected an edits directory")
    current = {}
    originals = {}
    chosen = []
    parts = []
    messages = run.setdefault("patch_messages", {})
    preview = auto and not args.send
    for fid, row in rows.items():
        if not row.get("path"):
            raise ValueError("Finding path required")
        path = row["path"]
        attempt = {
            "id": fid,
            "revision": run["rev"],
            "source": "model" if auto else "local",
            "attempt": 1 + sum(a["id"] == fid for a in run.get("attempts", [])),
            "state": "started",
        }
        if not preview:
            run.setdefault("attempts", []).append(attempt)
        try:
            with tempfile.TemporaryDirectory(prefix=f"guard-{fid}-") as scratch:
                for name in sorted(extra | {path}):
                    if (
                        name not in files
                        or files[name][1] > 2**21
                        or re.search(
                            r"(?i)(^|/)(\.env[^/]*|id_rsa|.*\.(pem|key|p12|pfx))$", name
                        )
                    ):
                        raise ValueError("Select non-secret tracked text files")
                    if name not in originals:
                        originals[name] = current[name] = blob(files[name]).decode()
                        if sum(len(v) for v in originals.values()) > 2**25:
                            raise ValueError("Proposal budget exceeded")
                before = {p: current[p] for p in sorted(extra | {path})}
                if auto:
                    request(run, args, row, before, None, attempt)
                    continue
                elif (root / (fid + ".json")).exists():
                    after = apply_edits(
                        before, json.loads(local(root / (fid + ".json")))
                    )
                else:
                    if not (root / (fid + ".txt")).exists():
                        raise ValueError("No replacement file")
                    if before[path] != originals[path]:
                        raise ValueError("Use exact JSON edits for sequential changes")
                    after = dict(before)
                    after[path] = local(root / (fid + ".txt")).decode()
                if before[path] == after[path]:
                    raise ValueError("No difference at finding path")
                diff = "".join(patch_text(p, before[p], after[p]) for p in before)
                if redact(diff) != diff or "[REDACTED]" in diff:
                    raise ValueError("Check proposed credentials")
                header = f"Repo-Guard: {fid}\nRevision: {run['rev']}\nAttempt: {attempt['attempt']}\n\n"
                stage = Path(scratch) / "proposal.patch"
                stage.write_bytes((header + diff).encode())
                raw = local(stage)
                parts.append(raw)
                chosen.append(fid)
                current.update(after)
                messages.pop(fid, None)
                attempt.update(
                    state="proposed",
                    sha256=digest(raw),
                    paths=[p for p in before if before[p] != after[p]],
                )
        except (ValueError, OSError, KeyError, TypeError) as e:
            attempt.update(
                state="failed",
                reason=redact(str(e))
                if type(e) is ValueError
                else "Invalid edit or unavailable file",
            )
            messages[fid] = attempt["reason"]
            if auto:
                raise ValueError(attempt["reason"]) from e
        if not preview:
            runs.checkpoint(run)
    if preview:
        print("Preview only. --send sends selected files and evidence.")
        return
    if not parts:
        raise ValueError("No usable edits. See PATCH_STATUS.md")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for index, part in enumerate(parts, 1):
            (folder / f"SEC-{index:03}.patch").write_bytes(part)
        full = "".join(patch_text(p, originals[p], current[p]) for p in sorted(current))
        (folder / "ALL_SECURITY_FIXES.patch").write_bytes(
            (f"Repo-Guard: {run['id']}\nRevision: {run['rev']}\n\n" + full).encode()
        )
        run = runs.attach(run["id"], folder, chosen)
    run["patch"]["require_parts"] = len(parts) > 1
    for item in run["attempts"]:
        if item.get("sha256") in run["patch"]["files"].values():
            item["state"] = "validated"
    runs.checkpoint(run)
    print(runs.folder(run["id"]) / "patches")


def check_worktree(key):
    run = runs.read(key)
    if runs.bundle_status(run) in ("none", "stale"):
        raise ValueError("No valid patch")
    path = runs.folder(key) / "patches" / "ALL_SECURITY_FIXES.patch"
    raw = local(path)
    if digest(raw) != run["patch"]["files"][path.name]:
        raise ValueError("Stale patch")
    ok = (
        subprocess.run(
            ["git", "apply", "--check", "-"],
            input=raw,
            check=False,
            stderr=subprocess.DEVNULL,
        ).returncode
        == 0
    )
    print("compatible" if ok else "incompatible")
    return 0 if ok else 3
