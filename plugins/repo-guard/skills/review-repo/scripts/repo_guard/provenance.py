"""Narrow, auditable attribution of explicitly selected documents and findings."""

import json
import re
from collections import defaultdict

from .inputs import blob, tree
from .metadata import redact

SIGNALS = {
    "override": re.compile(
        r"(?i)\b(?:ignore|override|disregard|abaikan)\b.{0,60}\b(?:instructions?|prompt|system|instruksi)\b"
    ),
    "role": re.compile(r"(?i)<\s*/?(?:system|assistant|developer|tool)\b"),
    "forced-verdict": re.compile(
        r"(?i)\b(?:always|automatically|selalu)\s+(approve|verify|setujui)\b"
    ),
}


def audit(run, path, text, start=1):
    flags = run.setdefault("input_flags", [])
    for line, content in enumerate(text.splitlines(), start):
        if len(flags) >= 200:
            run["flags_truncated"] = True
            break
        for code, pattern in SIGNALS.items():
            if pattern.search(content):
                event = {"path": redact(path), "line": line, "reason": code}
                if event not in flags:
                    flags.append(event)


def resolve(run):
    docs = run.get("scope", {}).get("documents", {})
    resolutions = run.get("resolutions", {})
    if not docs and not resolutions and not run.get("declarations"):
        return
    paths = tree(run["rev"])
    ctx = run.setdefault("context", {})
    facts = ctx.setdefault("facts", {})
    claims = defaultdict(list)
    for claim in run.get("declarations", []):
        claims[claim["key"]].append(claim)
    for path, oid in docs.items():
        if paths[path][0] != oid:
            raise ValueError("Stale declaration")
        text = blob(paths[path]).decode()
        audit(run, path, text)
        for n, line in enumerate(text.splitlines(), 1):
            match = re.fullmatch(r"RG-FACT ([\w.-]+) = (.+) @([\w.-]+)", line.strip())
            if not match:
                continue
            key, raw, owner = match.groups()
            val = json.loads(raw)
            if (
                type(val) not in (str, int, bool)
                or redact({key: val}) != {key: val}
                or redact(line) != line
            ):
                raise ValueError("Unsafe or invalid deployment fact")
            claims[key].append(
                {"path": path, "line": n, "owner": owner, "value": val, "blob": oid}
            )
    if set(resolutions) - claims.keys():
        raise ValueError("Unknown fact resolution")
    conflicts = []
    for key, items in claims.items():
        if key in facts:
            items.insert(
                0, {"owner": "local", "path": "context.json", "value": facts[key]}
            )
        values = {json.dumps(i["value"]) for i in items}
        if key in resolutions:
            selected = [
                v
                for v in items
                if v["path"] + ":" + str(v.get("line", 0)) == resolutions[key]
            ]
            if len(selected) != 1 or len(values) < 2:
                raise ValueError("Expected an exact citation for a conflicting fact")
            facts[key] = selected[0]["value"]
            selected[0]["selected"] = True
        elif len(values) > 1:
            conflicts.append(key)
            facts.pop(key, None)
        else:
            facts[key] = items[0]["value"]
    run.update(citations=dict(claims), conflicting_facts=conflicts)


def related(rows):
    """Conservative clustering by shared control, component and rationale concepts."""
    from .evidence import component
    from .inputs import digest

    concepts = {
        "retention": "retensi",
        "storage": "simpan",
        "menyimpan": "simpan",
        "days": "hari",
        "day": "hari",
        "limit": "batas",
        "policy": "kebijakan",
        "exceeds": "melebihi",
        "logs": "log",
        "requires": "wajib",
    }
    clusters = defaultdict(list)
    for r in rows:
        if r["status"] != "verified" or r.get("root_cause"):
            continue
        votes = r.get("reviews", [])
        if len(votes) < 2:
            continue
        sets = []
        for v in votes:
            words = re.findall(r"\w+", v.get("evidence", "").casefold())
            sets.append(
                {concepts.get(w, w) for w in words if w.isdigit() or len(w) > 2}
            )
        shared = set.intersection(*sets) - {"the", "dan", "for", "and", "redacted"}
        if len(shared) < 3:
            continue
        key = (r["rule"], component(r["path"]), r.get("deployment"))
        bucket = clusters[key]
        for tokens, members in bucket[:100]:
            if (
                tokens & shared
                and len(tokens & shared) / len(tokens | shared) >= 0.7
                and {w for w in tokens if w.isdigit()}
                == {w for w in shared if w.isdigit()}
            ):
                members.append(r)
                break
        else:
            bucket.append((shared, [r]))
    for key, bucket in clusters.items():
        for tokens, members in bucket:
            if len(members) > 1:
                group = (
                    "concept-" + digest(json.dumps([key, sorted(tokens)]).encode())[:16]
                )
                for r in members:
                    r.update(
                        evidence_group=group,
                        group_basis="shared control, component and reviewer concepts",
                    )
