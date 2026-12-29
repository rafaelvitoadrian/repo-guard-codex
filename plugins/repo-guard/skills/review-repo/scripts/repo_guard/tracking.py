"""Unresolved supplied reports for earlier PR pushes, scoped to Git lines that survived subsequent edits."""

import json

from .inputs import commit, digest, tree
from .integration import gate
from .reports import save
from .runs import root


def track(run, args, prefix, snapshot):
    earlier = {}
    cache = None
    number = getattr(args, "number", None)
    if number:
        cache = root() / f"pr-{number}-{digest(prefix.encode())[:12]}.json"
        if cache.exists():
            stored = json.loads(cache.read_text())
            if stored.get("base") == run.get("base"):
                earlier = stored["entries"]
        if getattr(args, "history_author", None):
            remote, gaps = earlier_comments(number, args.history_author, run["rev"])
            if gaps:
                raise ValueError(
                    "Trusted PR history incomplete. Retrieve original revisions and re-run before publishing"
                )
            earlier.update(remote)
            run["previous_reviews"] = {
                "matched": len(remote),
                "unavailable": gaps,
                "author": args.history_author,
            }
    if getattr(args, "prior_head", None):
        prior = commit(args.prior_head)
        if prior != run["rev"]:
            old = snapshot(prior, prefix, args.effort)
            files = tree(prior)
            earlier.update({r["id"]: record(r, files, prior) for r in old["rows"]})
    if cache is None and not earlier:
        return []
    files = tree(run["rev"])
    active = {r["id"]: record(r, files, run["rev"]) for r in run["rows"]}
    mapped = {}
    hold = []
    changed = []
    for fid, item in earlier.items():
        path = item["path"]
        line = translate(item, run["rev"], files, mapped)
        if line is None:
            changed.append(fid)
            continue
        item = dict(item, line=line or None, revision=run["rev"], blob=files[path][0])
        if fid in run.get("legacy", []) and all(
            active[fid][k] == item[k]
            for k in ("severity", "source_confidence", "path", "line")
        ):
            continue
        prev = {"rows": [item]}
        blocked = gate(prev, args.fail_on, args.min_confidence)
        if fid not in active or blocked:
            active[fid] = item
            hold.append(item)
    if cache:
        cache.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        save(
            cache, {"revision": run["rev"], "base": run.get("base"), "entries": active}
        )
    run["tracking"] = {
        "open": sorted(active),
        "held": [i["id"] for i in hold],
        "changed_requires_review": changed,
    }
    retained = {"rows": hold}
    gate(retained, args.fail_on, args.min_confidence)
    return retained["policy"]["blocked"]


def record(row, files, rev):
    return {
        "id": row["id"],
        "path": row["path"],
        "line": row.get("line"),
        "blob": files.get(row["path"], (None,))[0],
        "severity": row["severity"],
        "source_confidence": row.get("source_confidence", "unknown"),
        "revision": rev,
    }


def translate(item, rev, files, cache):
    """Return the mapped line only if it survived every diff hunk."""
    import re

    from .inputs import git

    path = item["path"]
    if not item.get("blob") or path not in files:
        return None
    line = item.get("line")
    if item["blob"] == files[path][0]:
        return line or 0
    if not line or files[path][1] > 2**21:
        return None
    key = item["revision"], path
    if key not in cache:
        if len(cache) >= 250:
            return None
        diff = git(
            "--literal-pathspecs",
            "diff",
            "--no-ext-diff",
            "--no-textconv",
            "--no-renames",
            "-U0",
            key[0],
            rev,
            "--",
            path,
        )
        cache[key] = re.findall(
            rb"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", diff, re.MULTILINE
        )
    if not cache[key]:
        return None
    offset = 0
    for a, b, _, d in cache[key]:
        start, removed, added = int(a), int(b or 1), int(d or 1)
        if start <= line < start + removed:
            return None
        if line >= start + removed and (removed or line > start):
            offset += added - removed
    return line + offset


def baseline(run, prior):
    old = {r["id"]: r for r in prior["rows"]}
    before, after = tree(prior["rev"]), tree(run["rev"])
    cache = {}
    legacy = []
    for row in run["rows"]:
        other = old.get(row["id"])
        fields = (
            "path",
            "rule",
            "severity",
            "source_confidence",
            "root_cause",
            "cvss4",
        )
        if (
            not other
            or row.get("location_check") not in {"file-present", "line-present"}
            or any(other.get(k) != row.get(k) for k in fields)
        ):
            continue
        if translate(record(other, before, prior["rev"]), run["rev"], after, cache) == (
            row["line"] or 0
        ):
            legacy.append(row["id"])
    run["legacy"] = sorted(legacy)


def earlier_comments(number, login, head):
    """Rebuild anchors from prior reviews, never accept executable text from comments."""
    import re
    import subprocess

    from .inputs import git, safe_path

    if not re.fullmatch(r"[a-zA-Z0-9-]{1,60}(?:\[bot\])?", login) or number < 1:
        raise ValueError("Explicit trusted review author required")
    endpoint = f"repos/{{owner}}/{{repo}}/pulls/{number}/comments?per_page=100"
    raw = subprocess.check_output(
        ["gh", "api", "--paginate", "--slurp", endpoint], timeout=45
    )
    if len(raw) > 16 * 1024 * 1024:
        raise ValueError("Too much PR history")
    result = {}
    seen = {}
    unavailable = 0
    for page in json.loads(raw):
        for c in page:
            if (
                c["user"]["login"] != login
                or c.get("in_reply_to_id")
                or c.get("side") != "RIGHT"
            ):
                continue
            match = re.search(
                r"<!-- repo-guard(?:-verified)?:([0-9a-f]{40}):([0-9a-f]{16}) -->\s*$",
                c["body"],
            )
            if not match:
                continue
            sha, fid = match.groups()
            if (
                c.get("original_commit_id") != sha
                or not c.get("original_line")
                or sha == head
            ):
                continue
            path = safe_path(c["path"])
            if sha not in seen:
                if len(seen) >= 100:
                    raise ValueError("Limit of 100 historical revisions")
                try:
                    git("cat-file", "-e", sha + "^{commit}")
                except subprocess.CalledProcessError:
                    unavailable += 1
                    continue
                seen[sha] = tree(sha)
            severity = re.search(
                r"\*\*(critical|high|medium|low|info|unknown)\*\*", c["body"]
            )
            if not severity or path not in seen[sha]:
                unavailable += 1
                continue
            result[fid] = record(
                {
                    "id": fid,
                    "path": path,
                    "line": int(c["original_line"]),
                    "severity": severity[1],
                },
                seen[sha],
                sha,
            )
    return result, unavailable
