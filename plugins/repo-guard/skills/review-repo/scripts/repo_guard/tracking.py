"""Unresolved supplied reports for earlier PR pushes, scoped to unchanged blobs."""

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
            earlier = json.loads(cache.read_text())["entries"]
    if getattr(args, "prior_head", None):
        prior = commit(args.prior_head)
        if prior != run["rev"]:
            old = snapshot(prior, prefix, args.effort)
            files = tree(prior)
            earlier = {r["id"]: record(r, files, prior) for r in old["rows"]}
    if cache is None and not earlier:
        return []
    files = tree(run["rev"])
    active = {r["id"]: record(r, files, run["rev"]) for r in run["rows"]}
    hold = []
    changed = []
    for fid, item in earlier.items():
        path = item["path"]
        if not item["blob"] or files.get(path, (None,))[0] != item["blob"]:
            changed.append(fid)
            continue
        prev = {"rows": [item]}
        blocked = gate(prev, args.fail_on, args.min_confidence)
        if fid not in active or blocked:
            active[fid] = item
            hold.append(item)
    if cache:
        cache.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        save(cache, {"revision": run["rev"], "entries": active})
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
        "blob": files.get(row["path"], (None,))[0],
        "severity": row["severity"],
        "source_confidence": row.get("source_confidence", "unknown"),
        "revision": rev,
    }
