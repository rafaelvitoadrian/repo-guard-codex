"""Proposals for verified entries, generated only from explicitly provided edits."""

import difflib
import re
import tempfile
from pathlib import Path

from . import runs
from .inputs import blob, commit, local, tree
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
    run = runs.read(args.run)
    if run.get("patch"):
        raise ValueError("Bundle already attached")
    rows = {r["id"]: r for r in run["rows"] if r["status"] == "verified"}
    if not rows:
        raise ValueError("No verified findings")
    messages = run.setdefault("patch_messages", {})
    if commit("HEAD") != run["rev"]:
        messages.update(
            dict.fromkeys(rows, "Revisi HEAD telah berubah. Ulangi review.")
        )
        runs.checkpoint(run)
        raise ValueError("Stale report. Review the current HEAD first.")
    if not args.edits:
        for fid, r in rows.items():
            print(fid, redact(r["path"]), fid + ".txt")
        return
    root = Path(args.edits)
    if not root.is_dir() or root.is_symlink():
        raise ValueError("Provide a real edits directory")
    files = tree(run["rev"])
    chosen = []
    patches = []
    touched = set()
    budget = 32 * 1024 * 1024
    for fid, r in rows.items():
        name = r["path"]
        try:
            if name in touched:
                raise ValueError("Overlapping edits require manual sequencing")
            edit = root / (fid + ".txt")
            if not edit.exists():
                raise ValueError("No replacement file")
            raw = local(edit)
            if len(raw) + files[name][1] > budget:
                raise ValueError("Proposal size limit reached")
            budget -= len(raw) + files[name][1]
            part = patch_text(name, blob(files[name]).decode(), raw.decode())
            if not part:
                raise ValueError("No difference")
        except (ValueError, OSError, KeyError) as exc:
            messages[fid] = (
                redact(str(exc))
                if type(exc) is ValueError
                else "File unavailable or not UTF-8"
            )
            continue
        chosen.append(fid)
        patches.append(part)
        touched.add(name)
    runs.checkpoint(run)
    if not patches or len(patches) > 999:
        raise ValueError("No usable edits or too many patches. See PATCH_STATUS.md")
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        for i, part in enumerate(patches, 1):
            (root / f"SEC-{i:03}.patch").write_bytes(part.encode())
        (root / "ALL_SECURITY_FIXES.patch").write_bytes("".join(patches).encode())
        runs.attach(run["id"], root, chosen)
    print(runs.folder(run["id"]) / "patches")


def suggest_pr(args):
    """Only single-line replacements from the exact accepted Git bundle."""
    from .inputs import digest, git
    from .integration import publish_comments
    from .pull import ensure_local, refs

    run = runs.read(args.run)
    base, head, state = refs(args.number)
    if (
        state != "open"
        or head != run["rev"]
        or runs.bundle_status(run) != "validated / accepted"
    ):
        raise ValueError("Expected an open PR at the approved revision")
    ensure_local(base)
    base = git("merge-base", base, head).decode().strip()
    rows = {r["id"]: r for r in run["rows"]}
    planned = []
    for name, fid in zip(
        sorted(n for n in run["patch"]["files"] if n.startswith("SEC-")),
        run["patch"]["order"],
    ):
        path = rows[fid]["path"]
        raw = local(runs.folder(run["id"]) / "patches" / name)
        if digest(raw) != run["patch"]["files"][name]:
            raise ValueError("Stale patch")
        text = raw.decode()
        # Require canonical output, including paths, without other changes.
        removed = [
            v[1:]
            for v in text.splitlines()
            if v.startswith("-") and not v.startswith("--- ")
        ]
        added = [
            v[1:]
            for v in text.splitlines()
            if v.startswith("+") and not v.startswith("+++ ")
        ]
        if (
            len(removed) != 1
            or len(added) != 1
            or "\x60" in added[0]
            or redact(text) != text
        ):
            raise ValueError("Only redaction-free single-line replacements supported")
        old = blob(tree(head)[path]).decode()
        lines = old.splitlines(True)
        n = rows[fid]["line"]
        if not n or lines[n - 1] != removed[0] + "\n":
            raise ValueError("Replacement must match reported line")
        lines[n - 1] = added[0] + "\n"
        if patch_text(path, old, "".join(lines)) != text:
            raise ValueError("Only canonical single-file proposals are supported")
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
        if not any(
            int(start) <= n < int(start) + int(size or b"1")
            for start, size in re.findall(
                rb"^@@ -[0-9,]+ \+(\d+)(?:,(\d+))? @@", diff, re.MULTILINE
            )
        ):
            raise ValueError("Reported line not in PR diff")
        tag = f"<!-- repo-guard-suggestion:{head}:{fid} -->"
        body = (
            "Repo Guard · "
            + fid
            + "\n\n\x60\x60\x60suggestion\n"
            + added[0]
            + "\n\x60\x60\x60\n"
            + tag
        )
        planned.append({"path": path, "line": n, "side": "RIGHT", "body": body})
    if len(planned) > 20:
        raise ValueError("Maximum 20 suggestions")
    import json

    print(json.dumps(planned, indent=2))
    if args.publish:
        publish_comments(run, args.number, planned)
