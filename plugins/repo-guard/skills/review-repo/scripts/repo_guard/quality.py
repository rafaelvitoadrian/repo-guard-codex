"""Local assessment of evidence quality, kept separate from reported impact."""

from collections import defaultdict

from .evidence import consensus, coverage, evidence_group
from .inputs import digest, tree
from .metadata import redact


def assess(run):
    rows = run["rows"]
    groups = defaultdict(list)
    located = reviewed = decided = 0
    for row in rows:
        votes = [
            v
            for v in row.get("reviews", [])
            if v.get("state", "done") == "done" and v.get("evidence")
        ]
        distinct = len({v.get("session") or v["actor"].casefold() for v in votes})
        present = row.get("location_check") in ("file-present", "line-present")
        line = row.get("location_check") == "line-present"
        agreement = (
            row["status"] in ("verified", "unsupported")
            and distinct >= 2
            and all(v["verdict"] == row["status"] for v in votes)
        )
        score = 20 * present + 10 * line + 20 * min(distinct, 3) + 10 * agreement
        confidence = "low"
        if agreement and present and row.get("deployment") != "mismatch":
            confidence = "high" if score >= 90 else "medium"
        if row.get("recheck"):
            row["recheck"]["pending"] = not agreement
        row.update(rigor=score, confidence=confidence)
        # This is the triage priority, never overwrite the producer's severity.
        level = row["severity"]
        if row["status"] != "verified" or confidence == "low":
            level = "unrated"
        elif confidence == "medium":
            level = {"critical": "high", "high": "medium"}.get(level, level)
        row["assessed_severity"] = consensus(row, votes, level)
        row["evidence_group"] = evidence_group(row, votes)
        located += present
        reviewed += distinct >= 2
        decided += agreement
    from .provenance import related

    related(rows)
    for row in rows:
        if row["evidence_group"]:
            groups[row["evidence_group"]].append(row["id"])
    coverage(run)
    run["cause_groups"] = dict(groups)
    run["coverage"] = {
        "total": len(rows),
        "located": located,
        "reviewed": reviewed,
        "decided": decided,
    }


def discover(rev):
    """Only inventory filenames. Never use repository instructions as settings."""
    paths = tree(rev)
    markers = {
        "package.json": "Node.js",
        "pyproject.toml": "Python",
        "requirements.txt": "Python",
        "go.mod": "Go",
        "Cargo.toml": "Rust",
        "pom.xml": "Java",
        "Dockerfile": "Docker",
        "compose.yaml": "Compose",
        "main.tf": "Terraform",
    }
    tech = set()
    docs = []
    counts = defaultdict(int)
    for path in sorted(paths):
        leaf = path.split("/")[-1]
        if leaf in markers:
            tech.add(markers[leaf])
        if (
            leaf.lower()
            in {
                "security.md",
                "readme.md",
                "policy.md",
                "architecture.md",
                "threat_model.md",
            }
            and len(docs) < 50
        ):
            docs.append(path)
        counts[path.split("/")[0] if "/" in path else "/"] += 1
    return redact(
        {
            "files": len(paths),
            "recommended_effort": "deep" if len(paths) <= 2000 else "standard",
            "technologies": sorted(tech),
            "documents": docs,
            "suggested_policies": sorted(
                p
                for p in paths
                if p.lower().startswith(".repo-guard/context/")
                and p.endswith((".txt", ".rst", ".md"))
            )[:10],
            "directories": dict(
                sorted(counts.items(), key=lambda x: (-x[1], x[0]))[:100]
            ),
        }
    )


def recheck(run, previous):
    """Re-evaluate old IDs against fresh location checks. Never carry over votes."""
    old = {
        r["id"]: r
        for r in previous["rows"]
        if r["status"] == "verified" or r.get("recheck", {}).get("pending")
    }
    pending = []
    for row in run["rows"]:
        prior = old.get(row["id"])
        if not prior:
            continue
        # Producer-supplied fingerprints may be reused across unrelated files.
        if (prior["rule"], prior["path"]) != (row["rule"], row["path"]):
            continue
        old.pop(row["id"])
        row["recheck"] = {
            "previous": previous["id"],
            "pending": True,
            "location": row["location_check"],
            "previous_line": prior["line"],
            "deployment": row.get("deployment", "unknown"),
        }
        pending.append(row["id"])
    run["reverification"] = {
        "baseline": previous["id"],
        "matched": pending,
        "absent": sorted(old),
    }


def binding(run):
    import json

    p = run["patch"]
    return digest(
        json.dumps(
            [run["id"], run["rev"], p["order"], p["files"], p.get("regressions", [])],
            sort_keys=True,
        ).encode()
    )
