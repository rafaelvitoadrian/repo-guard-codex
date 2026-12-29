"""Non-interactive verification of reports committed to a Git tree."""

import os
from pathlib import Path

from .inputs import (
    MAX_ROWS,
    blob,
    commit,
    delta,
    digest,
    inspect,
    merge,
    parse,
    safe_path,
    tree,
)
from .integration import comments, gate
from .metadata import fingerprints
from .quality import assess
from .reports import export, save, summary


def snapshot(ref, prefix, effort, base=None):
    files = tree(ref)
    rows = []
    inputs = []
    size = 0
    for path, entry in sorted(files.items()):
        if path.startswith(prefix + "/") and path.lower().endswith(
            (".sarif", ".sarif.json", ".json")
        ):
            size += entry[1]
            if size > 64 * 1024 * 1024 or len(inputs) >= 100:
                raise ValueError("Report budget exceeded")
            data = blob(entry)
            inputs.append(digest(data))
            rows.extend(parse(data, "input-" + str(len(inputs))))
            if len(rows) > MAX_ROWS:
                raise ValueError("Too many entries")
    return {
        "id": "ci-" + ref[:12],
        "rev": ref,
        "base": base,
        "stage": "complete",
        "effort": effort,
        "inputs": inputs,
        "rows": inspect(merge(fingerprints(rows, ref, effort)), ref, effort, base),
    }


def ci(args):
    head = commit(args.head)
    base = commit(args.base) if args.base else None
    prefix = safe_path(args.reports_dir)
    run = snapshot(head, prefix, args.effort, base)
    if base:
        prior = snapshot(base, prefix, args.effort)
        run["delta"] = delta(prior["rows"], run["rows"])
        run["base_inputs"] = len(prior["inputs"])
        if not getattr(args, "include_legacy", False):
            from .tracking import baseline

            baseline(run, prior)
    from .metadata import deployment
    from .tracking import track

    deployment(run)
    if args.effort != "quick":
        from .evidence import scope

        run["scope"] = scope(head, [], [], False)
    from .lifecycle import classify, footprint

    run.update(scope_check=footprint(run), sensitive=classify(run))
    assess(run)
    held = track(run, args, prefix, snapshot)
    blocked = gate(
        run, getattr(args, "fail_on", "off"), getattr(args, "min_confidence", "any")
    )
    if held:
        run["policy"]["blocked"] = sorted(set(run["policy"]["blocked"]) | set(held))
        blocked = True
    invalid = (args.require_reports and not run["inputs"]) or (
        args.strict
        and any(
            r["location_check"] not in ("line-present", "file-present")
            for r in run["rows"]
        )
    )
    run["ci_result"] = {
        "exit_code": 2 if invalid else 3 if blocked else 0,
        "strict": args.strict,
        "require_reports": args.require_reports,
        "run_id": os.environ.get("GITHUB_RUN_ID"),
        "workflow_sha": os.environ.get("GITHUB_WORKFLOW_SHA"),
    }
    text = summary(run)
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
            out.write(text + "\n")
    dest = Path(args.output)
    marker = dest / ".repo-guard-output"
    if dest.exists() and any(dest.iterdir()) and not marker.is_file():
        raise ValueError("Choose an empty output directory for CI")
    export(dest, run)
    if not marker.exists():
        marker.write_text("Generated reports only\n", encoding="utf-8")
    if args.require_reports and not run["inputs"]:
        print("No reports supplied")
        return 2
    if args.strict and any(
        r["location_check"]
        in {"missing", "line-missing", "unread", "no-location", "no-line", "unchecked"}
        for r in run["rows"]
    ):
        print("Unconfirmed report locations")
        return 2
    if getattr(args, "inline", False) or getattr(args, "publish", False):
        planned = comments(run, args.number, args.publish)
        save(dest / "inline.json", planned)
    return 3 if blocked else 0
