"""Local journal. Each checkpoint is atomic and bound to commit and input hashes."""

import json
import os
import re
import secrets
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from . import evidence
from .inputs import MAX_ROWS, clean, commit, digest, git, inspect, local, merge, parse
from .metadata import deployment, fingerprints, redact
from .patches import check
from .quality import assess, binding, discover, recheck
from .reports import export, save


def root():
    from .lifecycle import inside

    if not inside():
        home = Path(
            os.getenv("REPO_GUARD_HOME", Path.home() / ".local/state/repo-guard")
        )
        return home.resolve() / ("standalone-" + digest(str(Path.cwd()).encode())[:16])
    location = git("rev-parse", "--absolute-git-dir").decode().strip()
    custom = os.environ.get("REPO_GUARD_HOME")
    if custom:
        return Path(custom).expanduser().resolve() / digest(location.encode())[:16]
    return Path(location) / "repo-guard"


def entries():
    return sorted(root().glob("*/state.json"), reverse=True)


def folder(key):
    if key == "latest":
        items = entries()
        if not items:
            raise ValueError("No review history")
        return items[0].parent
    if not re.fullmatch(r"\d{8}T\d{12}Z-[a-f0-9]{6}", key):
        raise ValueError("Invalid run ID")
    return root() / key


@contextmanager
def writer(key):
    """Pin latest and prevent a second writer from clobbering panel results."""
    directory = folder(key)
    with (directory / "writer.lock").open("a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError(
                "Another writer is active. Use live or dashboard."
            ) from exc
        yield directory.name


def read(key, complete=True):
    run = json.loads((folder(key) / "state.json").read_text(encoding="utf-8"))
    if run.get("patch", {}).get("decision") == "accepted":
        try:
            require_approval(run)
        except ValueError:
            # A v3 decision lacks a vote binding. Never silently grandfather it.
            run["patch"].update(decision="pending", panel="needs-review")
    if complete and run["stage"] != "complete":
        raise ValueError("Run is incomplete. Resume first.")
    return run


def checkpoint(run):
    path = folder(run["id"])
    if run["stage"] == "complete":
        assess(run)
        export(path / "report", public(run))
    save(path / "state.json", run)


def public(run):
    clean = dict(run, inputs=[i["digest"] for i in run["inputs"]])
    clean.pop("dirty_files", None)
    return clean


def start(paths, ref, base, effort, pause=None, options=None):
    if len(paths) > 100:
        raise ValueError("Max 100 reports")
    key = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ-") + secrets.token_hex(
        3
    )
    files = []
    budget = 64 * 1024 * 1024
    for path in paths:
        data = local(path)
        budget -= len(data)
        if budget < 0:
            raise ValueError("Total input exceeds 64 MiB")
        files.append({"path": str(Path(path).absolute()), "digest": digest(data)})
    run = {
        "id": key,
        "rev": commit(ref),
        "base": commit(base) if base else None,
        "effort": effort,
        "inputs": files,
        "stage": "import",
        "processed": 0,
        "rows": [],
    }
    if effort == "auto":
        from .inputs import tree

        effort = run["effort"] = "deep" if len(tree(run["rev"])) <= 2000 else "standard"
    if effort != "quick":
        run["discovery"] = discover(run["rev"])
        run["scope"] = evidence.scope(
            run["rev"],
            getattr(options, "scope", []),
            getattr(options, "doc", []),
            getattr(options, "choose", False),
        )
    elif any(getattr(options, k, None) for k in ("scope", "doc", "choose", "revisit")):
        raise ValueError("Scope, context and revisit require standard or deep")
    if getattr(options, "revisit", None):
        run["revisit"] = read(options.revisit)["id"]
    if getattr(options, "command", None) == "triage":
        run["triage"] = True
        run["resolutions"] = {}
        for spec in getattr(options, "resolve_fact", []):
            name, _, location = spec.partition("=")
            if not location or name in run["resolutions"] or effort == "quick":
                raise ValueError(
                    "Use one --resolve-fact KEY=PATH:LINE for each conflict"
                )
            run["resolutions"][name] = location
        if (
            effort != "quick"
            and not run.get("revisit")
            and not getattr(options, "fresh", False)
        ):
            for entry in entries():
                prior = read(entry.parent.name, False)
                if (
                    prior["stage"] == "complete"
                    and prior.get("scope", {}).get("folders") == run["scope"]["folders"]
                    and prior["base"] == run["base"]
                    and {a["path"] for a in prior["inputs"]}
                    == {a["path"] for a in files}
                    and any(r["status"] == "verified" for r in prior["rows"])
                ):
                    run["revisit"] = prior["id"]
                    break
    ctx = root() / "context.json"
    if ctx.is_file():
        from .metadata import context

        run["context"] = context(ctx)
    from .contextual import declarations

    if any(
        getattr(options, k, None)
        for k in ("deployment", "connector_export", "github_facts")
    ):
        run["declared_keys"] = sorted(
            {
                k
                for f in files
                for row in parse(local(f["path"]), "preview")
                for k in row["preconditions"]
            }
        )
    run["declarations"] = declarations(options, run)
    run["mode"] = getattr(options, "command", "review")
    from .lifecycle import worktree

    run["change_effort"] = getattr(options, "change_effort", None)
    run["workspace"] = worktree(private=True)
    run["dirty_files"] = run["workspace"].pop("dirty_files", [])
    run["dirty"] = (
        bool(git("status", "--porcelain", "--untracked-files=normal"))
        if not os.environ.get("GIT_ALTERNATE_OBJECT_DIRECTORIES")
        else None
    )
    folder(key).mkdir(mode=0o700, parents=True)
    with writer(key):
        checkpoint(run)
        print("Run", key, flush=True)
        return resume(key, pause)


def stop_requested(run):
    import time

    path = folder(run["id"]) / "control"
    while path.exists():
        mode = path.read_text().strip()
        if mode == "cancel":
            return True
        if mode != "pause":
            break
        time.sleep(0.25)
    return False


def resume(key, pause=None):
    run = read(key, False)
    if run["stage"] == "complete":
        return run
    for i, source in enumerate(run["inputs"]):
        if stop_requested(run):
            return run
        data = local(source["path"])
        if digest(data) != source["digest"]:
            raise ValueError("Input changed. Restore original or start a new review.")
        if i < run["processed"]:
            continue
        from .provenance import audit

        audit(run, f"input-{i + 1}", data.decode(errors="replace"))
        rows = parse(data, f"input-{i + 1}")
        if len(rows) + len(run["rows"]) > MAX_ROWS:
            raise ValueError("Too many entries")
        run["rows"].extend(rows)
        run["processed"] = i + 1
        checkpoint(run)
        if pause == "file":
            return run
    if run["stage"] == "import":
        run["rows"] = merge(fingerprints(run["rows"], run["rev"], run["effort"]))
        if run.get("revisit"):
            evidence.revisit(run, read(run["revisit"]))
            if len(run["rows"]) > MAX_ROWS:
                raise ValueError("Too many entries")
        from .lifecycle import classify

        run["sensitive"] = classify(run)
        evidence.filter_rows(run)
        from .provenance import resolve

        resolve(run)
        deployment(run)
        run["stage"] = "locations"
        checkpoint(run)
        if pause == "import":
            return run
    if run["stage"] == "locations":
        inspect(run["rows"], run["rev"], run["effort"], run["base"])
        if run.get("revisit"):
            recheck(run, read(run["revisit"]))
        for item in [] if run.get("revisit") else entries():
            if item.parent.name >= run["id"]:
                continue
            prior = json.loads(item.read_text(encoding="utf-8"))
            if (
                prior["stage"] == "complete"
                and prior["base"] == run["base"]
                and prior["effort"] == run["effort"]
                and prior.get("scope", {}).get("folders", [])
                == run.get("scope", {}).get("folders", [])
                and {i["path"] for i in prior["inputs"]}
                == {i["path"] for i in run["inputs"]}
            ):
                recheck(run, prior)
                break
        run["stage"] = "export"
        checkpoint(run)
        if pause == "locations":
            return run
    from .lifecycle import classify, footprint

    run["scope_check"] = footprint(run)
    run["sensitive"] = run.get("sensitive", False) or classify(run)
    run["stage"] = "complete"
    checkpoint(run)
    return run


def decide(key, path):
    """Join independent responses for the same run, revision and finding."""
    run = read(key)
    doc = json.loads(local(path))
    if doc["run"] != run["id"] or doc["revision"] != run["rev"]:
        raise ValueError("Wrong review or revision")
    if run.get("patch"):
        raise ValueError("Decisions locked after patch check. Start a new review.")
    rows = {r["id"]: r for r in run["rows"]}
    seen = set()
    if not isinstance(doc["decisions"], list):
        raise TypeError("Expected a list of decisions")
    for item in doc["decisions"]:
        fid = item["id"]
        if fid in seen or fid not in rows:
            raise ValueError("Duplicate or unknown finding ID")
        seen.add(fid)
        votes = []
        for role in ("triage", "verifier"):
            v = item[role]
            if v["verdict"] not in ("verified", "unsupported", "needs-review"):
                raise ValueError("Invalid verdict")
            votes.append(
                {
                    "actor": clean(v["actor"], 80),
                    "severity": evidence.rating(v.get("severity", "unknown")),
                    "verdict": v["verdict"],
                    "evidence": clean(v["evidence"], 1024),
                }
            )
        if votes[0]["actor"].casefold() == votes[1]["actor"].casefold():
            raise ValueError("Use distinct reviewers")
        row = rows[fid]
        row["reviews"] = redact(votes)
        verdict = (
            votes[0]["verdict"]
            if votes[0]["verdict"] == votes[1]["verdict"]
            else "needs-review"
        )
        if verdict == "verified" and row.get("conflicts"):
            verdict = "needs-review"
        if verdict == "verified" and row["location_check"] not in (
            "file-present",
            "line-present",
        ):
            verdict = "needs-review"
        row["status"] = verdict
    if not seen:
        raise ValueError("No decisions")
    checkpoint(run)
    return run


def bundle_files(directory):
    parts = sorted(directory.glob("SEC-*.patch"))
    files = parts + [directory / "ALL_SECURITY_FIXES.patch"]
    if (
        not parts
        or directory.is_symlink()
        or any(not re.fullmatch(r"SEC-\d{3}\.patch", p.name) for p in parts)
    ):
        raise ValueError("Expected SEC-NNN.patch in a real directory")
    if sum(p.stat().st_size for p in files) > 64 * 1024 * 1024:
        raise ValueError("Patch set exceeds 64 MiB")
    return {p.name: digest(local(p)) for p in files}


def attach(key, path, ids):
    run = read(key)
    if run.get("patch"):
        raise ValueError(
            "A bundle is already recorded. Start a new run for a new version."
        )
    source = Path(path).absolute()
    files = bundle_files(source)
    verified = {r["id"] for r in run["rows"] if r["status"] == "verified"}
    if (
        len(ids) != len(files) - 1
        or len(set(ids)) != len(ids)
        or not set(ids) <= verified
    ):
        raise ValueError("Provide one distinct verified ID per ordered patch")
    dest = folder(run["id"]) / "patches"
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp) / "patches"
        stage.mkdir(mode=0o700)
        for name in files:
            (stage / name).write_bytes(local(source / name))
        if files != bundle_files(stage):
            raise ValueError("Patch files changed")
        check(stage, run["rev"])
        stage.rename(dest)
    run["patch"] = {
        "files": files,
        "order": ids,
        "require_parts": len(ids) > 1,
        "state": "validated",
        "decision": "pending",
    }
    checkpoint(run)
    return run


def bundle_status(run):
    p = run.get("patch")
    if not p:
        return "none"
    try:
        if bundle_files(folder(run["id"]) / "patches") != p["files"]:
            return "stale"
    except (OSError, ValueError):
        return "stale"
    return p["state"] + " / " + p["decision"]


def mark(key, choice, reason=None):
    run = read(key)
    if bundle_status(run) in {"none", "stale"}:
        raise ValueError("No valid patch set")
    if choice == "accepted":
        require_approval(run)
    for attempt in run.get("attempts", []):
        if attempt.get("sha256") in run["patch"]["files"].values():
            attempt["decision"] = choice
    run["patch"]["decision"] = choice
    run["patch"]["reason"] = (
        redact(clean(reason, 512))
        if reason
        else (
            "Ditolak oleh pengguna. Alasan tidak diberikan."
            if choice == "rejected"
            else None
        )
    )
    checkpoint(run)
    return run


def require_approval(run):
    from .panel import ROLES, vote_result

    p = run["patch"]
    last = next(
        (v for v in reversed(run.get("panels", [])) if v["kind"] == "patch"), {}
    )
    votes = last.get("votes", [])
    if (
        p.get("panel") != "approve"
        or last.get("result") != "approve"
        or last.get("binding") != binding(run)
        or [v["actor"] for v in votes] != ROLES["patch"]
        or vote_result("patch", votes) != "approve"
    ):
        raise ValueError("Three independent approvals required for this exact bundle")
    if p.get("require_parts") or p.get("parts"):
        for fid in p["order"]:
            part = next(
                (
                    q
                    for q in reversed(run.get("panels", []))
                    if q["target"] == "patch:" + fid
                ),
                {},
            )
            if (
                part.get("binding") != binding(run)
                or part.get("result") != "approve"
                or [v["actor"] for v in part.get("votes", [])] != ROLES["patch"]
                or vote_result("patch", part["votes"]) != "approve"
            ):
                raise ValueError("Approve each individual patch before the bundle")
    latest = {
        (
            t["command"],
            t.get("part"),
            t.get("check_behavior"),
            tuple(t.get("contracts", [])),
        ): t["after"]
        if type(t["before"]) is int and t.get("behavior") != "changed"
        else None
        for t in p.get("regressions", [])
    }
    if any(status != 0 for status in latest.values()):
        raise ValueError("Regression tests did not pass")
