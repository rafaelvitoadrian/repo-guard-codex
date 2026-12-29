"""CI panel for committed reports. Requires explicit consent and complete sessions."""

import tempfile
from pathlib import Path

from . import panel, runs
from .ci import snapshot
from .inputs import blob, commit, safe_path, tree
from .integration import gate
from .tracking import baseline


def verify(args):
    if not args.send or not args.source:
        raise ValueError("Automated panels require --source --send")
    revision = commit(args.head)
    base = commit(args.base) if args.base else None
    prefix = safe_path(args.reports_dir)
    target = Path(args.output)
    if target.exists():
        raise ValueError("Select a fresh CI output")
    with tempfile.TemporaryDirectory() as temp:
        files = []
        remaining = 64 * 1024 * 1024
        for name, entry in sorted(tree(revision).items()):
            if name.startswith(prefix + "/") and name.lower().endswith(
                (".sarif", ".json")
            ):
                remaining -= entry[1]
                if remaining < 0 or len(files) >= 100:
                    raise ValueError("CI input budget exceeded")
                path = Path(temp) / f"{len(files)}.json"
                path.write_bytes(blob(entry))
                files.append(path)
        if not files:
            raise ValueError("Required reports unavailable")
        run = runs.start(files, revision, base, "deep")
    run["mode"] = "panel"
    if run["sensitive"]:
        # Withhold the entire mixed report. Never send these entries to a model in CI.
        gate(run, args.fail_on, args.min_confidence)
        run["ci_result"] = {"exit_code": 2, "incomplete": True, "withheld": True}
        runs.checkpoint(run)
        from .reports import export

        export(target, runs.public(run))
        return 2
    if base:
        from .inputs import delta

        run["delta"] = delta(snapshot(base, prefix, "deep")["rows"], run["rows"])
    if base and not args.include_legacy:
        baseline(run, snapshot(base, prefix, "deep"))
    selected = [r for r in run["rows"] if r["id"] not in set(run.get("legacy", []))]
    if len(selected) > 100:
        raise ValueError("CI review limited to 100 findings")
    args.run = run["id"]
    with runs.writer(args.run):
        work = []
        for row in selected:
            args.target = row["id"]
            work.append((args.target, panel.prepare(args, run)))
        rc = panel.execute(args, run, work) if work else 0
        incomplete = bool(rc) or any(
            r["status"] not in ("verified", "unsupported") for r in selected
        )
        from .tracking import track

        args.effort = "deep"
        held = track(run, args, prefix, snapshot)
        blocked = gate(run, args.fail_on, args.min_confidence, source=False)
        if held:
            unseen = set(held) - {r["id"] for r in run["rows"]}
            run["policy"]["blocked"] = sorted(set(run["policy"]["blocked"]) | unseen)
            blocked = blocked or bool(unseen)
        rc = 2 if incomplete else 3 if blocked else 0
        run["ci_result"] = {
            "exit_code": rc,
            "incomplete": incomplete,
            "required": len(selected),
        }
        runs.checkpoint(run)
        from .reports import export

        export(target, runs.public(run))
        print("Reviewed", len(selected), "eligible findings")
        return rc
