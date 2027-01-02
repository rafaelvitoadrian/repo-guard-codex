"""Local project facts, revision-stable identities and export hygiene."""

import json
import re
from collections import defaultdict
from html import escape
from urllib.parse import quote

from . import __version__
from .inputs import blob, clean, digest, local, tree

SECRET = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)"
    r"|(?:gh[pousr]_|github_pat_|sk-|xox[baprs]-)[\w-]{10,}"
    r"|(?:AKIA|ASIA)[A-Z0-9]{16}"
    r"|eyJ[\w-]+\.[\w-]+\.[\w-]+"
    r"|\b(?:bearer|basic)\s+[a-z0-9._~+/=-]+"
    r"|(?:https?|postgres(?:ql)?|mysql|redis|mongodb)://[^/\s]+@"
    r"|(?:password|passwd|api[-_]?key|access[-_]?token|token|secret|authorization)['\"]?\s*[:=]\s*(?:(?:bearer|basic)\s+)?(?:\"[^\"\n]*\"|'[^'\n]*'|[^\s,;]+)",
    re.IGNORECASE | re.DOTALL,
)


def redact(value):
    if isinstance(value, str):
        return SECRET.sub("[REDACTED]", value)
    if isinstance(value, list):
        return [redact(v) for v in value]
    if isinstance(value, dict):
        return {
            redact(k): (
                "[REDACTED]"
                if re.fullmatch(
                    r"(?i)password|passwd|api[_-]?key|access[_-]?token|token|secret|authorization",
                    str(k),
                )
                else redact(v)
            )
            for k, v in value.items()
        }
    return value


def context(path):
    raw = json.loads(local(path))
    if not isinstance(raw, dict) or set(raw) - {
        "environment",
        "facts",
        "requires",
        "components",
        "notes",
    }:
        raise ValueError("Use environment, facts, requires, components and notes only")

    def facts(obj):
        if not isinstance(obj, dict) or any(
            type(v) not in (bool, str, int) for v in obj.values()
        ):
            raise ValueError("Use boolean, string or integer deployment facts")
        return {clean(k): clean(v) if isinstance(v, str) else v for k, v in obj.items()}

    result = {
        "environment": clean(raw["environment"]),
        "facts": facts(raw.get("facts", {})),
        "requires": {clean(k): facts(v) for k, v in raw.get("requires", {}).items()},
        "components": {},
        "notes": clean(raw.get("notes", "-"), 2048),
    }
    for name, deps in raw.get("components", {}).items():
        if not isinstance(deps, list):
            raise TypeError("Dependencies must be a list")
        result["components"][clean(name)] = [clean(v) for v in deps]
    if result != redact(result) or len(json.dumps(result)) > 32768:
        raise ValueError("Remove credentials or shorten context (32 KiB)")
    return result


def deployment(run):
    ctx = run.get("context", {})
    facts = ctx.get("facts", {})
    for row in run["rows"]:
        required = dict(ctx.get("requires", {}).get(row["rule"], {}))
        declared = row.get("preconditions", {})
        conflicts = {
            k
            for k, v in declared.items()
            if k in required and json.dumps(v) != json.dumps(required[k])
        }
        required.update(declared)
        row["required"] = required

        def authority(key):
            sources = run.get("citations", {}).get(key, [])
            selected = [s for s in sources if s.get("selected")] or sources
            return any(
                s.get("kind") == "git" and s.get("complete") for s in selected
            ) and all(
                json.dumps(s["value"]) == json.dumps(facts.get(key))
                for s in sources
                if s.get("kind") == "git"
            )

        missing = sorted(set(required) - facts.keys())
        mismatch = sorted(
            k
            for k, v in required.items()
            if k in facts and (type(v) != type(facts[k]) or v != facts[k])
        )
        row["deployment"] = (
            "mismatch"
            if mismatch
            else "unknown"
            if missing or not required
            else "matches"
        )
        row["conflicts"] = sorted(
            conflicts | set(required).intersection(run.get("conflicting_facts", []))
        )
        row["conditions"] = [
            {
                "key": key,
                "result": "conflict"
                if key in row["conflicts"]
                else "unknown"
                if key in missing
                else "not met"
                if key in mismatch and authority(key)
                else "unknown"
                if key in mismatch
                else "met",
                "sources": run.get("citations", {}).get(key, []),
            }
            for key in required
        ]
        row["missing_facts"] = missing
        row["mismatched_facts"] = mismatch


def fingerprints(rows, rev, effort):
    """Prefer producer anchors. Otherwise disambiguate repeated source lines by ordinal."""
    by_path = defaultdict(list)
    for row in rows:
        if not row.get("anchor") and row["path"] and row["line"] and effort != "quick":
            by_path[row["path"]].append(row)
    files = tree(rev) if by_path else {}
    budget = 64 * 1024 * 1024
    for path, group in by_path.items():
        if path not in files or files[path][1] > min(budget, 2 * 1024 * 1024):
            continue
        data = blob(files[path])
        budget -= len(data)
        if b"\0" in data or data.count(b"\n") > 100000:
            continue
        lines = data.split(b"\n")
        targets = {r["line"] for r in group}
        counts = defaultdict(int)
        anchors = {}
        for n, line in enumerate(lines, 1):
            norm = line.strip()
            if not norm:
                continue
            counts[norm] += 1
            if n in targets:
                anchors[n] = digest(norm) + ":" + str(counts[norm])
        for row in group:
            if row["line"] in anchors:
                row["anchor"] = "source:" + anchors[row["line"]]
    for row in rows:
        anchor = row.pop("anchor", None)
        row["identity"] = anchor.split(":")[0] if anchor else "location"
        if anchor and anchor.startswith("repoGuard:"):
            row["id"] = anchor.split(":")[1]
        elif anchor:
            row["id"] = digest(json.dumps([row["rule"], row["path"], anchor]).encode())[
                :16
            ]
        row["fingerprint"] = row["id"]
    return rows


def independent_decision(row):
    """Only suppress with complete, independent, unanimous votes."""
    votes = row.get("reviews", [])
    distinct = {v.get("session") or v.get("actor", "").casefold() for v in votes}
    if (
        len(votes) < 2
        or len(distinct) != len(votes)
        or "" in distinct
        or any(v.get("state", "done") != "done" or not v.get("evidence") for v in votes)
    ):
        return False
    return all(v["verdict"] == row["status"] for v in votes)


def decision_reason(row):
    """Give the reason, without passing private evidence into SARIF."""
    votes = row.get("reviews", [])
    if not votes:
        return "Belum ada putusan peninjau"
    if len({v["verdict"] for v in votes}) > 1:
        return "Peninjau berbeda pendapat"
    if independent_decision(row):
        if row["status"] == "unsupported":
            return "Peninjau independen sepakat menolak temuan"
        if row["status"] == "verified":
            return "Peninjau independen mengonfirmasi temuan"
    if row.get("conflicts"):
        return "Konflik bukti deployment"
    return "Bukti atau suara independen belum lengkap"


def sarif(run):
    levels = {
        "critical": "error",
        "high": "error",
        "medium": "warning",
        "low": "note",
        "info": "note",
        "unknown": "none",
    }
    results = []
    from .outcomes import effective

    for row in run["rows"]:
        reason = decision_reason(row)
        result = {
            "ruleId": row["rule"],
            "level": levels[effective(row)],
            "message": {
                "text": f"{row['rule']} · {row['status']} · {row['location_check']}"
            },
            "partialFingerprints": {"repoGuard/v1": row["id"]},
            "properties": {
                "status": row["status"],
                "decision_reason": reason,
                "deployment": row.get("deployment", "unknown"),
                "severity": effective(row),
                "source_severity": row.get("source_severity", row["severity"]),
                **{
                    key: row[key]
                    for key in (
                        "root_cause",
                        "cwe",
                        "preconditions",
                        "was_suppressed",
                        "prior_reasons",
                        "previous_status",
                        "impact",
                        "recommendation",
                        "source_confidence",
                        "rigor",
                        "confidence",
                        "assessed_severity",
                    )
                    if row.get(key) is not None
                },
            },
        }
        if row.get("cvss4"):
            result["properties"]["cvss_vector"] = row["cvss4"]["vector"]
        if row["status"] == "unsupported" and independent_decision(row):
            result["suppressions"] = [
                {
                    "kind": "external",
                    "status": "accepted",
                    "justification": reason,
                }
            ]
        if row["path"]:
            physical = {"artifactLocation": {"uri": quote(row["path"])}}
            if row["line"]:
                physical["region"] = {"startLine": row["line"]}
            result["locations"] = [{"physicalLocation": physical}]
        results.append(result)
    return {
        "version": "2.1.0",
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "runs": [
            {
                "tool": {"driver": {"name": "Repo Guard", "version": __version__}},
                "results": results,
            }
        ],
    }


def architecture(run):
    """Collapsible Git inventory plus explicitly declared component links."""
    files = tree(run["rev"])
    affected = defaultdict(int)
    for r in run["rows"]:
        affected[r["path"]] += 1
    groups = defaultdict(list)
    for name, (_, size) in sorted(files.items()):
        directory, _, leaf = name.rpartition("/")
        groups[directory or "/"].append((leaf, size, affected[name]))
    links = run.get("context", {}).get("components", {})
    parts = [f"<h2>Peta proyek · {len(files)} file</h2>"]
    if links:
        nodes = sorted(set(links).union(*links.values()))
        anchors = {name: f"node-{i}" for i, name in enumerate(nodes)}

        def cards(names):
            return (
                " ".join(
                    f'<a href="#{anchors[name]}">{escape(name)}</a>' for name in names
                )
                or "—"
            )

        parts.append(
            "<style>a{display:inline-block;text-decoration:none;background:#d1f8e9;padding:6px;margin:2px;color:#123f42;border-radius:6px}section{padding:12px;background:white;margin:8px}section:target{outline:3px solid teal; background:#ebfffa}</style><h3>Komponen · pilih untuk menelusuri relasi</h3>"
            + cards(nodes)
        )
        for name in nodes:
            inbound = [k for k, v in links.items() if name in v]
            parts.append(
                f'<section id="{anchors[name]}"><b>{escape(name)}</b><p>← Dipakai oleh {cards(inbound)}</p><p>→ Memakai {cards(links.get(name, []))}</p></section>'
            )
    parts.append("<h3>Direktori dan entri laporan</h3>")
    for directory, items in groups.items():
        parts.append(
            f"<details><summary>{escape(redact(directory))} · {len(items)} file · {sum(n for _, _, n in items)} entri</summary><ul>"
        )
        for name, size, n in items:
            parts.append(f"<li>{escape(redact(name))} · {size:,} B · {n} entri</li>")
        parts.append("</ul></details>")
    return "".join(parts)
