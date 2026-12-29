"""Local policy and optional GitHub delivery for user-selected reports."""

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .inputs import commit, git
from .metadata import redact
from .outcomes import effective

LEVELS = ("off", "info", "low", "medium", "high", "critical")


def gate(run, threshold, minimum="any", source=True):
    levels = ["any", "low", "medium", "high"]
    field = "source_confidence" if source else "confidence"
    legacy = set(run.get("legacy", []))

    def impact(r):
        return r["severity"] if source else effective(r)

    blocked = [
        r["id"]
        for r in run["rows"]
        if threshold != "off"
        and r["id"] not in legacy
        and (source or r.get("status") != "unsupported")
        and (
            r.get(field, "unknown") == "unknown"
            or levels.index(r[field]) >= levels.index(minimum)
        )
        and (
            impact(r) == "unknown" or LEVELS.index(impact(r)) >= LEVELS.index(threshold)
        )
    ]
    run["policy"] = {
        "threshold": threshold,
        "minimum": minimum,
        "field": field,
        "blocked": blocked,
    }
    return bool(blocked)


def comments(run, number, publish, verified=False):
    """Only annotate new entries on added lines. Never include report text."""
    if run.get("sensitive"):
        print("PR feedback withheld for a sensitive report")
        return []
    base = git("merge-base", run["base"], run["rev"]).strip().decode()
    added = set(run["delta"]["added"])
    cache = {}
    planned = []
    for r in run["rows"]:
        path = r["path"]
        if (
            r["id"] not in added
            or not path
            or path != redact(path)
            or r["location_check"] != "line-present"
        ):
            continue
        if path not in cache:
            diff = git(
                "--literal-pathspecs",
                "diff",
                "--no-ext-diff",
                "--no-textconv",
                "--unified=0",
                base,
                run["rev"],
                "--",
                path,
            )
            cache[path] = [
                range(int(start), int(start) + int(size or b"1"))
                for start, size in re.findall(
                    rb"^@@ -[0-9,]+ \+(\d+)(?:,(\d+))? @@", diff, re.MULTILINE
                )
            ]
        if not any(r["line"] in interval for interval in cache[path]):
            continue
        tag = f"<!-- repo-guard:{run['rev']}:{r['id']} -->"
        body = f"Repo Guard · **{r['severity']}** · ID {r['id']}. Entri baru dari laporan. Perlu verifikasi independen.\n{tag}"
        if verified:
            blocked = r["id"] in run["policy"]["blocked"]
            tag = f"<!-- repo-guard-verified:{run['rev']}:{r['id']} -->"
            body = f"Repo Guard · {r['id']} · verified **{effective(r)}** · confidence {r['confidence']}. {len(r['reviews'])} independent votes. Gate {run['policy']['threshold']} · {'blocked' if blocked else 'below threshold'}.\n{tag}"
        planned.append({"path": path, "line": r["line"], "side": "RIGHT", "body": body})
        if len(planned) >= 20:
            break
    print("Inline PR:", len(planned), "publishing" if publish else "preview")
    summary = ""
    if verified:
        counts = run.get("feedback_counts", {})
        summary = (
            f"Repo Guard · {'blocked' if run['policy']['blocked'] else 'passed'} · threshold {run['policy']['threshold']} · "
            f"{len(run['rows'])} verified · {len(run.get('legacy', []))} legacy · "
            f"{len(run['rows']) - len(planned)} outside inline review · "
            f"{len(run.get('tracking', {}).get('held', []))} retained · "
            f"{counts.get('unsupported', 0)} unsupported.\n\n"
        )
        if run.get("patch"):
            tests = run["patch"].get("automatic_tests", {})
            summary += f"Approved by panel {len(run['patch']['order'])} · tests {tests.get('status', 'not run')} · {len(run.get('patch_messages', {}))} withheld. See PATCH_STATUS.md for reasons."
        else:
            summary += (
                "No approved patch bundle for this stage. See the workflow receipt."
            )
        from collections import Counter

        from .artifacts import patch_state

        if run.get("patch_messages") or run.get("patch"):
            counts = Counter(patch_state(run, row) for row in run["rows"])
            summary += "\n\nPatch outcomes · " + " · ".join(
                f"{key} {n}" for key, n in sorted(counts.items())
            )
        print(summary)
    if publish and (planned or summary):
        publish_comments(run, number, planned, summary)
    return planned


def publish_comments(run, number, planned, summary="", stage="review"):
    endpoint = "repos/{owner}/{repo}/pulls/" + str(number)

    def gh(*args, payload=None):
        return subprocess.check_output(["gh", "api", *args], input=payload)

    head = gh(endpoint, "--jq", ".head.sha").decode().strip()
    if head != run["rev"]:
        raise ValueError("PR changed during review")
    existing = gh(
        "--paginate", endpoint + "/comments?per_page=100", "--jq", ".[].body"
    ).decode()
    pending = [
        item for item in planned if item["body"].splitlines()[-1] not in existing
    ]
    if summary:
        from .inputs import digest

        tag = f"<!-- repo-guard-{stage}-summary:{head}:{digest(summary.encode())[:12]} -->"
        reviews = gh(
            "--paginate", endpoint + "/reviews?per_page=100", "--jq", ".[].body"
        ).decode()
        if tag in reviews and not pending:
            return
        summary += "\n" + tag
    if pending or summary:
        payload = {"commit_id": head, "event": "COMMENT", "comments": pending}
        if summary:
            payload["body"] = summary
        gh(
            endpoint + "/reviews",
            "--method",
            "POST",
            "--input",
            "-",
            payload=json.dumps(payload).encode(),
        )


def isolate(args):
    """Offline Linux bubblewrap runner: only system binaries, package and Git objects."""
    exe = shutil.which("bwrap")
    if not exe:
        raise ValueError("bubblewrap required; no unsandboxed fallback")
    head = commit(args.head)
    base = commit(args.base) if args.base else None
    objects = Path(git("rev-parse", "--git-path", "objects").decode().strip()).resolve()
    fmt = git("rev-parse", "--show-object-format").decode().strip()
    target = Path(args.output)
    if target.exists():
        raise ValueError("Choose a new output directory")
    code = """import sys,subprocess,os
sys.path.insert(0,'/app')
subprocess.run(['git','init','-q','--object-format='+sys.argv.pop(1)],check=True)
os.environ['GIT_ALTERNATE_OBJECT_DIRECTORIES']='/objects'
from repo_guard.cli import main
raise SystemExit(main())"""
    with tempfile.TemporaryDirectory() as tmp:
        cmd = [
            exe,
            "--unshare-all",
            "--die-with-parent",
            "--new-session",
            "--clearenv",
            "--cap-drop",
            "ALL",
            "--setenv",
            "PATH",
            "/usr/bin:/bin",
            "--setenv",
            "HOME",
            "/tmp",
            "--setenv",
            "LC_ALL",
            "C.UTF-8",
            "--ro-bind",
            "/usr",
            "/usr",
            "--symlink",
            "usr/bin",
            "/bin",
            "--symlink",
            "usr/lib",
            "/lib",
            "--symlink",
            "usr/lib64",
            "/lib64",
            "--dev",
            "/dev",
            "--proc",
            "/proc",
            "--tmpfs",
            "/tmp",
            "--ro-bind",
            str(objects),
            "/objects",
            "--ro-bind",
            str(Path(__file__).resolve().parent),
            "/app/repo_guard",
            "--bind",
            tmp,
            "/out",
            "--chdir",
            "/tmp",
            "/usr/bin/python3",
            "-IB",
            "-c",
            code,
            fmt,
            "ci",
            "--head",
            head,
            "--effort",
            args.effort,
            "--reports-dir=" + args.reports_dir,
            "--output=/out",
            "--fail-on",
            args.fail_on,
            "--min-confidence",
            args.min_confidence,
        ]
        if base:
            cmd += ["--base", base]
        if args.prior_head:
            cmd += ["--prior-head", commit(args.prior_head)]
        if args.include_legacy:
            cmd += ["--include-legacy"]
        if args.strict:
            cmd.append("--strict")
        if args.require_reports:
            cmd.append("--require-reports")
        result = subprocess.run(cmd, check=False, timeout=300)
        if not (Path(tmp) / "report.json").is_file():
            raise ValueError("Isolated check failed; no fallback")
        target.mkdir(parents=True, mode=0o700, exist_ok=False)
        for name in (
            "index.html",
            "report.json",
            "REPORT.md",
            "findings.json",
            "findings.jsonl",
            "results.sarif",
            ".gitignore",
            "PRECONDITIONS.md",
            "COVERAGE.md",
            "PATCH_STATUS.md",
            "TRIAGE.md",
            "audit.json",
            "verified.json",
            "verified.jsonl",
            "verified.sarif",
            "VERIFIED.md",
            "integrity.json",
            "patches.jsonl",
        ):
            src = Path(tmp) / name
            if src.is_symlink() or not src.is_file():
                raise ValueError("Invalid sandbox output")
            shutil.copyfile(src, target / name)
        return result.returncode
