"""Canonical diff formatting and optional delivery of approved suggestions."""

import difflib
import re

from . import runs
from .inputs import blob, local, tree
from .metadata import redact


def patch_text(path, old, new):
    if not re.fullmatch(r"[a-zA-Z0-9_./+-]+", path):
        raise ValueError("Use an external diff for special filenames")
    if any("\0" in x or (x and not x.endswith("\n")) for x in (old, new)):
        raise ValueError("Only newline-terminated text files are supported")
    return "".join(
        difflib.unified_diff(
            old.splitlines(True), new.splitlines(True), "a/" + path, "b/" + path
        )
    )


def suggest(args):
    from .drafts import build

    return build(args)


def suggest_pr(args):
    """Render exact, reviewed blocks and withhold unsafe or out-of-diff replacements."""
    from .inputs import digest, git
    from .integration import publish_comments
    from .pull import ensure_local, refs

    run = runs.read(args.run)
    if run.get("sensitive"):
        raise ValueError("Sensitive PR feedback withheld")
    allowed = "validated / accepted"
    if args.panel_approved:
        if run.get("ci_result", {}).get("incomplete", True):
            raise ValueError("Complete CI review required")
        runs.require_approval(run)
        allowed = "validated / pending"
    base, head, state = refs(args.number)
    if state != "open" or head != run["rev"] or runs.bundle_status(run) != allowed:
        raise ValueError("Expected an open PR at the approved revision")
    ensure_local(base)
    base = git("merge-base", base, head).decode().strip()
    rows = {r["id"]: r for r in run["rows"]}
    planned = []
    withheld = []
    files = tree(head)
    for name, fid in zip(
        sorted(n for n in run["patch"]["files"] if n.startswith("SEC-")),
        run["patch"]["order"],
    ):
        path = rows[fid]["path"]
        raw = local(runs.folder(run["id"]) / "patches" / name)
        if digest(raw) != run["patch"]["files"][name]:
            raise ValueError("Stale patch")
        text = raw.decode()
        if text.startswith("Repo-Guard: "):
            header, _, text = text.partition("\n\n")
            header = header.split("\nConfidence: ")[0]
            if not re.fullmatch(
                rf"Repo-Guard: {fid}\nRevision: {head}\nAttempt: [1-9][0-9]*", header
            ):
                raise ValueError("Unexpected patch header")
        old = blob(files[path]).decode()
        diff = git(
            "--literal-pathspecs",
            "diff",
            "--no-ext-diff",
            "--no-textconv",
            "-U0",
            base,
            head,
            "--",
            path,
        )
        spans = [
            range(int(start), int(start) + int(size or 1))
            for start, size in re.findall(
                rb"^@@ -[0-9,]+ \+(\d+)(?:,(\d+))? @@", diff, re.MULTILINE
            )
        ]
        try:
            items = blocks(path, old, text, spans, rows[fid]["line"], head, fid)
            if len(items) + len(planned) > 20:
                raise ValueError("GitHub inline limit")
            if any(
                item["path"] == v["path"]
                and item.get("start_line", item["line"]) <= v["line"]
                and v.get("start_line", v["line"]) <= item["line"]
                for item in items
                for v in planned
            ):
                raise ValueError("Overlapping ranges")
            planned.extend(items)
        except ValueError as exc:
            withheld.append(f"{fid} · {exc} · inspect the approved bundle privately")
    import json

    print(json.dumps({"suggestions": planned, "fallback": withheld}, indent=2))
    if args.publish:
        summary = (
            "Repo Guard · "
            + str(len(planned))
            + " inline suggestions. Review the fixes before applying."
        )
        if withheld:
            import os

            summary += "\n\n" + "\n".join(withheld)
            slug = os.getenv("GITHUB_REPOSITORY", "")
            run_id = os.getenv("GITHUB_RUN_ID", "")
            if (
                os.getenv("GITHUB_ACTIONS") == "true"
                and re.fullmatch(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+", slug)
                and re.fullmatch(r"[0-9]{1,24}", run_id)
            ):
                summary += f"\n\nCheck [workflow artifacts](https://github.com/{slug}/actions/runs/{run_id}) for PATCH_INDEX.md once the approved upload finishes."
            else:
                summary += (
                    "\n\nRefer to PATCH_INDEX.md locally. No attachment uploaded."
                )
        publish_comments(run, args.number, planned, summary, "fixes")


def blocks(path, old, text, spans, reported, head, fid):
    """Reconstruct one file and require a canonical round trip before suggesting any block."""
    import unicodedata

    if (
        not reported
        or redact(text) != text
        or "[REDACTED]" in text
        or any(
            unicodedata.category(c) in ("Cc", "Cf") and c not in "\n\t" for c in text
        )
    ):
        raise ValueError("Content not suitable for inline review")
    data = text.splitlines(True)
    if data[:2] != ["--- a/" + path + "\n", "+++ b/" + path + "\n"]:
        raise ValueError("Expected a single canonical file")
    before = old.splitlines(True)
    result = []
    planned = []
    pos = 0
    i = 2
    while i < len(data):
        hunk = re.fullmatch(r"@@ -(\d+)(?:,\d+)? \+\d+(?:,\d+)? @@\n", data[i])
        if not hunk or not pos <= int(hunk[1]) - 1 <= len(before):
            raise ValueError("Incompatible patch hunk")
        first = int(hunk[1]) - 1
        result.extend(before[pos:first])
        pos = first
        i += 1
        while i < len(data) and not data[i].startswith("@@ "):
            if data[i].startswith(" "):
                result.append(data[i][1:])
                pos += 1
                i += 1
                continue
            start = pos + 1
            while i < len(data) and data[i].startswith("-"):
                pos += 1
                i += 1
            added = []
            while i < len(data) and data[i].startswith("+"):
                added.append(data[i][1:])
                i += 1
            if (
                not added
                or start > pos
                or not any(start in s and pos in s for s in spans)
            ):
                raise ValueError("Replacement outside PR lines or unsupported hunk")
            body = "".join(added)
            if "\x60" in body or len(body) > 16000:
                raise ValueError("Replacement cannot be displayed safely")
            result.extend(added)
            marker = f"<!-- repo-guard-suggestion:{head}:{fid}:{start}-{pos} -->"
            entry = {
                "path": path,
                "line": pos,
                "side": "RIGHT",
                "body": f"Repo Guard · {fid}\n\n\x60\x60\x60suggestion\n{body}\x60\x60\x60\n{marker}",
            }
            if start != pos:
                entry.update(start_line=start, start_side="RIGHT")
            planned.append(entry)
    result.extend(before[pos:])
    if patch_text(path, old, "".join(result)) != text or not any(
        p.get("start_line", p["line"]) <= reported <= p["line"] for p in planned
    ):
        raise ValueError("Patch does not match this finding at HEAD")
    return planned
