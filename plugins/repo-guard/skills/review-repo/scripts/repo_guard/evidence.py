"""Evidence selection and scoring for supplied reports only."""

import json
import re
from collections import Counter
from pathlib import Path

from .inputs import blob, clean, digest, safe_path, tree
from .metadata import redact

RATINGS = ("unknown", "info", "low", "medium", "high", "critical")


def rating(value):
    if value not in RATINGS:
        raise ValueError("Invalid reviewer severity")
    return value


def cvss4(vector):
    if not vector:
        return None
    vector = clean(vector, 512)
    if not re.fullmatch(
        r"CVSS:4\.0(?:/[A-Z]{1,4}:(?:[A-Z]|Clear|Green|Amber|Red))+", vector
    ):
        raise ValueError("Expected a CVSS 4.0 vector")
    try:
        from cvss import CVSS4
    except ImportError:
        return {"vector": vector, "status": "unscored (install cvss 3.6)"}
    try:
        metric = CVSS4(vector)
        return {
            "vector": vector,
            "score": float(metric.scores()[0]),
            "severity": metric.severities()[0].lower(),
        }
    except Exception as exc:
        raise ValueError("Invalid CVSS 4.0 vector") from exc


def consensus(row, votes, level):
    ratings = sorted(
        (
            rating(v.get("severity", "unknown"))
            for v in votes
            if v.get("severity", "unknown") != "unknown"
        ),
        key=RATINGS.index,
        reverse=True,
    )
    row["reviewer_severities"] = ratings
    if level != "unrated" and len(ratings) >= 2:
        # A level must be supported by at least two independent reviewers.
        level = (
            ratings[1]
            if level == "unknown"
            else min(level, ratings[1], key=RATINGS.index)
        )
    return level


def evidence_group(row, votes):
    # Require matching independent rationales, same rule, same complete evidence set.
    if row.get("root_cause"):
        return row["root_cause"]
    if row["status"] != "verified" or len(votes) < 2:
        return None
    reasons = sorted(" ".join(v["evidence"].casefold().split()) for v in votes)
    if any(len(v) < 20 or "[redacted]" in v for v in reasons):
        return None
    return "ev-" + digest(json.dumps([row["rule"], reasons]).encode())[:16]


def component(path):
    return (
        path.split("/", 1)[0] if path and "/" in path else "/" if path else "(unknown)"
    )


def select(values, label):
    for i, v in enumerate(values, 1):
        print(i, ascii(v))
    chosen = input(label + " (nomor dipisah koma, Enter untuk default) > ").strip()
    if not chosen:
        return []
    ids = [int(v) for v in chosen.split(",")]
    if any(n < 1 or n > len(values) for n in ids):
        raise ValueError("Invalid selection")
    return [values[i - 1] for i in ids]


def scope(rev, folders, documents, interactive):
    paths = tree(rev)
    counts = Counter(component(path) for path in paths)
    if interactive:
        folders = select(sorted(counts), "Komponen") or folders
        documents = (
            select(
                sorted(p for p in paths if p.lower().endswith((".md", ".txt", ".rst"))),
                "Dokumen",
            )
            or documents
        )
    folders = [safe_path(p) if p != "/" else p for p in folders]
    if any(not any(contains(path, f) for path in paths) for f in folders):
        raise ValueError("Selected component is absent from this revision")
    if len(documents) > 10:
        raise ValueError("At most ten context documents")
    docs = {}
    for name in documents:
        name = safe_path(name)
        if (
            name not in paths
            or not name.lower().endswith((".md", ".txt", ".rst"))
            or paths[name][1] > 16384
        ):
            raise ValueError("Use a tracked text document up to 16 KiB")
        docs[name] = paths[name][0]
    return {"folders": folders, "documents": docs, "inventory": dict(counts)}


def contains(path, folder):
    return bool(path) and (
        component(path) == "/"
        if folder == "/"
        else path == folder or path.startswith(folder + "/")
    )


def filter_rows(run):
    scope = run.get("scope", {})
    folders = scope.get("folders")
    if not folders:
        return
    kept = []
    excluded = Counter()
    for r in run["rows"]:
        if any(contains(r["path"], f) for f in folders):
            kept.append(r)
        else:
            excluded[component(r["path"])] += 1
    run["rows"] = kept
    scope["excluded"] = dict(excluded)


def coverage(run):
    scope = run.get("scope", {})
    grouped = {}
    for name, n in scope.get("inventory", {}).items():
        grouped[name] = {
            "files": n,
            "entries": 0,
            "reviewed": 0,
            "excluded": scope.get("excluded", {}).get(name, 0),
        }
    for row in run["rows"]:
        g = grouped.setdefault(
            component(row["path"]),
            {"files": 0, "entries": 0, "reviewed": 0, "excluded": 0},
        )
        g["entries"] += 1
        g["reviewed"] += int(row["status"] in ("verified", "unsupported"))
    for name, g in grouped.items():
        outside = scope.get("folders") and not any(
            component(f + "/x") == name if f != "/" else name == "/"
            for f in scope["folders"]
        )
        g["reason"] = (
            "outside selected scope"
            if outside
            else "no supplied findings"
            if not g["entries"]
            else "awaiting decisions"
            if g["entries"] != g["reviewed"]
            else "reviewed"
        )
    run["components_review"] = grouped


def supplement(run, row, source, radius=4):
    if not 0 <= radius <= 100:
        raise ValueError("Use a radius of 0..100 lines")
    docs = run.get("scope", {}).get("documents", {})
    if not docs and not source:
        return {}
    paths = tree(run["rev"])
    data = {}
    if docs:
        data["documents"] = {}
        for name, oid in docs.items():
            if paths[name][0] != oid or paths[name][1] > 16384:
                raise ValueError("Stale context document")
            data["documents"][name] = blob(paths[name]).decode()
    if source:
        name = row.get("path")
        n = row.get("line")
        if (
            name not in paths
            or not n
            or paths[name][1] > 2 * 1024 * 1024
            or re.search(r"(?i)(^|/)(\.env[^/]*|id_rsa|.*\.(pem|key|p12|pfx))$", name)
        ):
            raise ValueError("Need a reported line in a tracked, non-secret text file")
        text = blob(paths[name]).decode()
        lines = text.split("\n")
        if "\0" in text or n > len(lines) - int(text.endswith("\n")):
            raise ValueError("Source location unavailable")
        lo = max(0, n - radius - 1)
        data["source"] = {
            "path": name,
            "start": lo + 1,
            "text": "\n".join(lines[lo : n + radius]),
        }
    return redact(data)


def revisit(run, prior):
    """Re-open absent verified entries only for identical Git blobs."""
    previous = tree(prior["rev"])
    current = tree(run["rev"])
    known = {r["id"] for r in run["rows"]}
    restored = []
    for old in prior["rows"]:
        path = old.get("path")
        if (
            old["status"] != "verified"
            or old["id"] in known
            or not path
            or path not in current
            or current[path] != previous.get(path)
        ):
            continue
        row = {
            k: old[k]
            for k in (
                "id",
                "rule",
                "severity",
                "path",
                "line",
                "identity",
                "fingerprint",
                "source_confidence",
                "root_cause",
                "cvss4",
            )
            if k in old
        }
        row.update(status="needs-review", sources=["prior-report"], count=1)
        run["rows"].append(row)
        restored.append(row["id"])
    run["restored_ids"] = restored


def triage_paths(paths):
    result = []
    for p in paths:
        f = Path(p)
        if f.is_dir() and not f.is_symlink():
            if (f / "results.sarif").is_file():
                result.append(f / "results.sarif")
            else:
                result.extend(sorted(f.glob("*.sarif")))
                result.extend(sorted(f.glob("*.json")))
        else:
            result.append(f)
    if not result:
        raise ValueError("No SARIF or JSON supplied")
    return result
