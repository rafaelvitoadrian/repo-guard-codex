"""Local operations. No model requests or network."""

import json
import os
import secrets
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from . import runs
from .inputs import MAX_ROWS, digest, git, inspect, local, merge, parse
from .metadata import deployment, fingerprints, redact


def key():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ-") + secrets.token_hex(
        3
    )


def inside():
    try:
        git("rev-parse", "--absolute-git-dir")
    except (FileNotFoundError, subprocess.CalledProcessError):
        return False
    return True


def standalone(args, paths):
    if any(
        (
            args.base,
            args.ref != "HEAD",
            args.source,
            args.send,
            args.read,
            args.excerpt,
            args.expand,
            args.doc,
            args.scope,
            args.deployment,
            args.connector_export,
            args.github_facts,
            args.revisit,
            args.pause_after,
            args.evidence_dir,
            args.choose,
            args.resolve_fact,
            args.tui,
            args.sealed,
        )
    ):
        raise ValueError(
            "Outside Git use triage REPORTS without source, model or revision options"
        )
    rows = []
    inputs = []
    size = 0
    for p in paths:
        raw = local(p)
        size += len(raw)
        if size > 64 * 1024 * 1024 or len(inputs) >= 100:
            raise ValueError("Report budget exceeded")
        inputs.append({"path": str(Path(p).absolute()), "digest": digest(raw)})
        rows.extend(parse(raw, "input-" + str(len(inputs))))
        if len(rows) > MAX_ROWS:
            raise ValueError("Too many entries")
    run = {
        "id": key(),
        "rev": "unavailable",
        "mode": "standalone",
        "stage": "complete",
        "effort": "quick",
        "inputs": inputs,
        "input_set": digest(json.dumps([i["digest"] for i in inputs]).encode()),
        "processed": len(inputs),
        "base": None,
        "rows": inspect(merge(fingerprints(rows, None, "quick")), None, "quick"),
    }
    deployment(run)
    run["sensitive"] = classify(run)
    runs.folder(run["id"]).mkdir(mode=0o700, parents=True)
    runs.checkpoint(run)
    print("Tanpa Git · revisi tidak tersedia · triase metadata saja")
    return run


def stats(run):
    from .broker import token_count
    from .capabilities import metrics
    from .model_policy import total

    panels = run.get("panels", [])
    sessions = [
        v
        for p in panels
        for v in p["votes"]
        if not v.get("reused")
        and (v.get("session") or v.get("state") in ("done", "failed"))
    ]
    sessions.extend(run.get("privacy_checks", []))
    sessions.extend(a for a in run.get("attempts", []) if a["source"] == "model")
    counts = [token_count(s) for s in sessions]
    return {
        "id": run["id"],
        "stage": run["stage"],
        "model_panels": [metrics(p) for p in panels],
        "failed_stages": sorted(
            {
                p["kind"]
                for p in panels
                if any(v.get("state") == "failed" for v in p["votes"])
            }
        ),
        "author_sessions_unpriced": sum(
            a.get("source") == "model"
            and a.get("actual_usd") is None
            and a.get("estimated_usd") is None
            for a in run.get("attempts", [])
        ),
        "privacy_sessions_unpriced": sum(
            v.get("actual_usd") is None and v.get("estimated_usd") is None
            for v in run.get("privacy_checks", [])
        ),
        "decided": run.get("coverage", {}).get("decided"),
        "failed": sum(v.get("state") in ("failed", "cancelled") for v in sessions),
        "sessions": sum(s.get("rounds", 1) for s in sessions),
        "known_tokens": sum(c for c in counts if c is not None),
        "known_cached_tokens": sum(
            (v.get("usage") or {}).get("cached_input_tokens", 0) for v in sessions
        ),
        "unknown_cache": sum(
            "cached_input_tokens" not in (v.get("usage") or {}) for v in sessions
        ),
        "unconfirmed_requests": sum(
            a["result"] == "temporary" for v in sessions for a in v.get("requests", [])
        ),
        "actual_usd": total(sessions, "actual_usd"),
        "estimated_usd": total(sessions, "estimated_usd"),
        "unknown_usage": counts.count(None),
        "estimated_usd_known_panels": (
            sum(p["estimated_usd"] for p in panels if "estimated_usd" in p)
            if any("estimated_usd" in p for p in panels)
            else None
        ),
        "unpriced_panels": sum(
            p.get("actual_usd") is None and "estimated_usd" not in p for p in panels
        ),
        "patches": len(run.get("patch", {}).get("order", [])),
    }


def fork_review(name):
    """Immutable-by-convention original bundle, fresh approvals on a new run."""
    from .inputs import commit

    with runs.writer(name) as pinned:
        run = runs.read(pinned)
        if runs.bundle_status(run) in ("none", "stale") or run["rev"] != commit("HEAD"):
            raise ValueError("Expected intact bundle at HEAD")
        run.update(
            id=key(),
            supersedes=pinned,
            previous_files=run["patch"]["files"],
            panels=[p for p in run.get("panels", []) if p["kind"] == "finding"],
        )
        for k in (
            "patch",
            "attempts",
            "privacy_checks",
            "patch_messages",
            "ci_result",
            "policy",
            "progress",
            "stamp",
        ):
            run.pop(k, None)
        runs.folder(run["id"]).mkdir(mode=0o700)
        runs.checkpoint(run)
        print(run["id"])


def worktree(private=False):
    if os.getenv("GIT_ALTERNATE_OBJECT_DIRECTORIES"):
        return {}
    flags = git(
        "status", "--porcelain=v1", "-z", "--untracked-files=normal", "--no-renames"
    ).split(b"\0")
    result = {
        "staged": sum(f[:1] not in (b" ", b"?") for f in flags if f),
        "unstaged": sum(f[1:2] not in (b" ", b"?") for f in flags if f),
        "untracked": sum(f.startswith(b"??") for f in flags),
    }

    if private:
        result["dirty_files"] = [
            digest(f[3:]) for f in flags if f and not f.startswith(b"??")
        ]
    return result


def policies(rev):
    from .inputs import tree

    return sorted(
        p
        for p, (_, size) in tree(rev).items()
        if size <= 16384
        and (
            p.lower()
            in (
                "policy.md",
                "readme.md",
                "security.md",
                "threat_model.md",
                ".github/security.md",
            )
            or p.startswith(".repo-guard/context/")
            and p.endswith((".md", ".txt", ".rst"))
        )
        and redact(p) == p
    )[:10]


def overview(request=""):
    from .inputs import commit
    from .onboarding import plan

    available = inside()
    reports = [
        p.name
        for p in (
            sorted(Path("reports").glob("*"))
            if not Path("reports").is_symlink()
            else []
        )
        if not p.is_symlink()
        and p.is_file()
        and p.suffix.lower() in (".json", ".sarif")
    ]
    info = {
        "reports": reports[:100],
        "count": len(reports),
        "suggested": "triage reports" if reports else "Threat Model",
        "sends_data": False,
    }
    if available:
        info.update(
            branch=git("branch", "--show-current").decode().strip(),
            workspace=worktree(),
        )
        try:
            revision = commit("HEAD")
        except subprocess.CalledProcessError:
            info.update(
                revision=None, documents=[], suggested="Commit first for Git review"
            )
        else:
            documents = policies(revision)
            info.update(
                revision=revision,
                documents=documents,
                policy_blobs={
                    p: git("rev-parse", "--verify", revision + ":" + p).decode().strip()
                    for p in documents
                },
                diff_files=len(
                    git(
                        "diff", "--name-only", "-z", "--no-ext-diff", revision, "--"
                    ).split(b"\0")
                )
                - 1,
                model="disabled until --send",
                cost="no model usage",
            )
            saved = runs.root() / "interview.json"
            if saved.exists():
                previous = json.loads(local(saved))
                info["saved_threat_model"] = {
                    "revision": previous.get("revision"),
                    "current": previous.get("revision") == revision,
                    "selected": False,
                }
    else:
        info["revision"] = None
        info["suggested"] = "triage reports" if reports else "Threat Model"
    info.update(plan(request, bool(info.get("revision")), bool(reports)))
    print(json.dumps(redact(info), indent=2))


def footprint(run):
    scope = run.get("scope", {})
    sparse = (
        subprocess.run(
            ["git", "config", "--bool", "core.sparseCheckout"],
            capture_output=True,
            check=False,
        ).stdout.strip()
        == b"true"
    )
    return {
        "inventory_files": sum(scope.get("inventory", {}).values()),
        "sparse": sparse,
        "excluded": sum(scope.get("excluded", {}).values()),
        "unlocated": [
            r["id"]
            for r in run["rows"]
            if r.get("location_check") not in ("line-present", "file-present")
        ],
        "input_count": len(run["inputs"]),
        "entries": len(run["rows"]),
    }


def classify(run):
    return any(
        set(r.get("cwe", ())) & {"CWE-798", "CWE-259", "CWE-321", "CWE-671"}
        for r in run["rows"]
    )


def launcher(args):
    if args.command == "start":
        overview(" ".join(args.request))
    elif args.command == "new-patch-version":
        fork_review(args.run)
    elif args.command == "usage":
        rows = [stats(runs.read(p.parent.name, False)) for p in runs.entries()]
        print(json.dumps({"runs": len(rows), "history": rows}, indent=2))
    elif args.command == "providers":
        from .capabilities import matrix

        report = matrix(args.check)
        if args.last_run:
            if not args.check:
                raise ValueError("Choose --check PROVIDER with --last-run")
            details = stats(runs.read(args.last_run, False))
            panels = [p for p in details["model_panels"] if p["provider"] == args.check]
            report[args.check]["journal"] = {
                "run": details["id"],
                "panels": panels,
                "evidence": "recorded responses only"
                if panels
                else "no recorded panel for this provider",
                "live_probe": False,
            }
        print(json.dumps(report, indent=2))
        if args.check and report[args.check]["missing"]:
            return 2
    else:
        raise ValueError("Unknown local command")


def transient(args, parser):
    """Use a fresh private journal. Never delete a prior journal."""
    import tempfile

    from . import cli
    from .reports import export

    if (
        not args.results_dir
        or Path(args.results_dir).exists()
        or args.revisit
        or args.pause_after
        or args.resume_agents
        or args.tui
    ):
        raise ValueError(
            "Specify a new --results-dir. Results-only mode has no resume, live TUI or patch history"
        )
    print(
        "Hanya hasil akhir. Jurnal sementara akan dibersihkan. Resume tidak tersedia."
    )
    previous = os.environ.get("REPO_GUARD_HOME")
    with tempfile.TemporaryDirectory(prefix="guard-transient-") as temp:
        try:
            ctx = runs.root() / "context.json"
            os.environ["REPO_GUARD_HOME"] = temp
            if ctx.exists():
                runs.root().mkdir(parents=True, exist_ok=True)
                (runs.root() / "context.json").write_bytes(local(ctx))
            code = cli.dispatch(
                parser,
                vars_copy(args, retention="journal", fresh=True, results_dir=None),
            )
            run = runs.read("latest")
            dest = Path(args.results_dir)
            dest.mkdir(mode=0o700, parents=True, exist_ok=False)
            export(dest, runs.public(run))
            print("Hasil akhir", dest.resolve())
            return code
        finally:
            if previous is None:
                os.environ.pop("REPO_GUARD_HOME", None)
            else:
                os.environ["REPO_GUARD_HOME"] = previous


def vars_copy(args, **kwargs):
    from argparse import Namespace

    return Namespace(**dict(vars(args), **kwargs))


def test_plan(run):
    from .inputs import tree

    names = tree(run["rev"])
    options = []
    if any(Path(n).name.startswith("test") and n.endswith(".py") for n in names):
        options.append(
            ["python3", "-m", "unittest", "discover"]
            + (["-s", "tests"] if any(n.startswith("tests/") for n in names) else [])
        )
    if "package.json" in names:
        options.append(["npm", "test"])
    if "go.mod" in names:
        options.append(["go", "test", "./..."])
    if "Cargo.toml" in names:
        options.append(["cargo", "test", "--offline"])
    print(
        json.dumps(
            {
                "suggestions": options,
                "executed": False,
                "approval": "Inspect trusted project tests before supplying --test-json. Requires Linux sandbox.",
            }
        )
    )


def preferences(args):
    """Use only an account-level display file. It cannot grant access to data or a model."""
    path = Path.home() / ".config" / "repo-guard" / "display.json"
    defaults = {
        "theme": "auto",
        "ascii": False,
        "reduced_motion": False,
        "reminders": True,
        "block_model": False,
        "budget_limit": 0,
    }
    if path.is_file():
        data = json.loads(local(path))
        if (
            not isinstance(data, dict)
            or set(data) - defaults.keys()
            or any(type(v) != type(defaults[k]) for k, v in data.items())
            or not 0 <= data.get("budget_limit", 0) <= 100000000
            or data.get("theme", "auto") not in ("auto", "light", "dark")
        ):
            raise ValueError(
                "Check display preferences in ~/.config/repo-guard/display.json"
            )
        defaults.update(data)
    if args.command == "read_display":
        return defaults
    if args.command == "preferences":
        from .reports import save

        if args.set:
            for pair in args.set:
                k, _, v = pair.partition("=")
                if k == "theme" and v in ("auto", "light", "dark"):
                    defaults[k] = v
                elif (
                    k == "budget_limit"
                    and v.isascii()
                    and v.isdigit()
                    and 0 <= int(v) <= 100000000
                ):
                    defaults[k] = int(v)
                elif k in (
                    "ascii",
                    "reduced_motion",
                    "reminders",
                    "block_model",
                ) and v in (
                    "on",
                    "off",
                ):
                    defaults[k] = v == "on"
                else:
                    raise ValueError(
                        "Choose theme=auto/light/dark, budget_limit=0..100000000 or ascii/reduced_motion/reminders/block_model=on/off"
                    )
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            save(path, defaults)
        if getattr(args, "return_settings", False):
            return defaults
        print(json.dumps(defaults))
    elif args.command == "remind":
        return defaults["reminders"]
    elif getattr(args, "send", False):
        if defaults["block_model"]:
            raise ValueError("Model access disabled in local preferences")
        if defaults["budget_limit"] > 0:
            args.budget = (
                defaults["budget_limit"]
                if args.budget is None
                else min(args.budget, defaults["budget_limit"])
            )
    if args.command == "dashboard" or getattr(args, "tui", False):
        if getattr(args, "theme", "auto") == "auto":
            args.theme = defaults["theme"]
        args.ascii = args.ascii or defaults["ascii"]
        args.reduced_motion = args.reduced_motion or defaults["reduced_motion"]
