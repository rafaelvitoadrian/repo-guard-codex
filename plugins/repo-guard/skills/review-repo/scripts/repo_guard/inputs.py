"""Report parsing and revision-bound checks. No execution of project code."""

import hashlib
import json
import re
import subprocess
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

LIMIT = 8 * 1024 * 1024
MAX_ROWS = 10000
LEVELS = {
    "error": "high",
    "warning": "medium",
    "note": "low",
    "none": "info",
    "informational": "info",
    "critical": "critical",
    "high": "high",
    "medium": "medium",
    "low": "low",
    "info": "info",
    "unknown": "unknown",
}


def git(*args):
    return subprocess.check_output(["git", *args], stderr=subprocess.PIPE)


def commit(ref):
    return (
        git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}")
        .decode()
        .strip()
    )


def digest(data):
    return hashlib.sha256(data).hexdigest()


def local(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > LIMIT:
        raise ValueError("Expected regular file up to 8 MiB")
    return path.read_bytes()


def tree(ref):
    # Git mode, SHA and byte count are metadata only. Never follow links.
    result = {}
    for line in git("ls-tree", "-rlz", ref).split(b"\0"):
        if not line:
            continue
        header, name = line.split(b"\t", 1)
        mode, kind, oid, size = header.split()
        if kind == b"blob" and mode.startswith(b"100"):
            result[name.decode(errors="replace")] = (oid.decode(), int(size))
    return result


def blob(entry):
    oid, size = entry
    if size > LIMIT:
        raise ValueError("Git file exceeds 8 MiB")
    return git("cat-file", "blob", oid)


def safe_path(s):
    if (
        not isinstance(s, str)
        or not s
        or not s.isprintable()
        or len(s) > 1024
        or re.search(r"[:\\\x00-\x1f\x7f]", s)
    ):
        raise ValueError("Use a repository-relative path")
    p = PurePosixPath(s)
    if p.is_absolute() or ".." in p.parts or not p.parts or ".git" in p.parts:
        raise ValueError("Invalid relative path")
    return str(p)


def clean(s, size=256):
    if not isinstance(s, str) or len(s) > size or not s.strip() or not s.isprintable():
        raise ValueError("Invalid text in report")
    return s.strip()


def array(value):
    if not isinstance(value, list):
        raise TypeError("Expected a list")
    return value


def records(data):
    doc = json.loads(data)
    if isinstance(doc, dict) and "runs" in doc:
        for run in array(doc["runs"]):
            rules = array(run.get("tool", {}).get("driver", {}).get("rules", []))
            lookup = {rule["id"]: rule for rule in rules}
            if len(lookup) != len(rules):
                raise ValueError("Duplicate SARIF rule")
            for item in array(run["results"]):
                index = item.get("ruleIndex", -1)
                if type(index) is not int or index < -1 or index >= len(rules):
                    raise ValueError("Invalid SARIF rule index")
                if index >= 0:
                    if item.get("ruleId", rules[index]["id"]) != rules[index]["id"]:
                        raise ValueError("Inconsistent SARIF rule")
                    item = dict(item, ruleId=rules[index]["id"])
                rule_props = lookup.get(item.get("ruleId"), {}).get("properties", {})
                locations = array(item.get("locations", [])) or [{}]
                for i, entry in enumerate(locations):
                    yield sarif_record(
                        item, entry.get("physicalLocation", {}), i, rule_props
                    )
    else:
        for item in array(doc["findings"] if isinstance(doc, dict) else doc):
            yield item


def sarif_record(item, loc, index, rule_props):
    props = item.get("properties", {})
    from .metadata import redact

    uri = loc.get("artifactLocation", {}).get("uri")
    reasons = [
        redact(" ".join(entry["justification"].split())[:512])
        for entry in array(item.get("suppressions", []))
        if isinstance(entry.get("justification"), str)
        and entry["justification"].strip()
    ][:8]
    if props.get("decision_reason"):
        reasons.append(redact(clean(props["decision_reason"], 512)))
    reasons.extend(redact(clean(v, 512)) for v in array(props.get("prior_reasons", []))[:8])
    reasons = list(dict.fromkeys(reasons))[:8]
    anchor = item.get("partialFingerprints", {}).get(
        "primaryLocationLineHash"
    ) or item.get("fingerprints", {}).get("primaryLocationLineHash")
    if anchor and index:
        anchor = digest(json.dumps([anchor, index]).encode())
    return {
        "rule": item.get("ruleId"),
        "preconditions": props.get("preconditions", {}),
        "cwe": [
            props.get("cwe"),
            props.get("cwe_id"),
            props.get("other_cwe_ids"),
            props.get("tags"),
            [rule_props.get(k) for k in ("tags", "cwe", "cwe_id", "other_cwe_ids")],
        ],
        "prior_reasons": reasons,
        "previous_status": props.get("status")
        if props.get("status") in ("verified", "unsupported")
        else props.get("previous_status") or props.get("status"),
        "was_suppressed": bool(item.get("suppressions") or props.get("was_suppressed")),
        **{k: item.get("properties", {}).get(k) for k in ("impact", "recommendation")},
        "fingerprint": anchor,
        "guard_id": item.get("partialFingerprints", {}).get("repoGuard/v1")
        if index == 0
        else None,
        "path": unquote(uri) if uri else None,
        "line": loc.get("region", {}).get("startLine"),
        "severity": item.get("properties", {}).get(
            "severity", item.get("level", "warning")
        )
        if item.get("partialFingerprints", {}).get("repoGuard/v1")
        else item.get("level", "warning"),
        "cvss_vector": item.get("properties", {}).get("cvss_vector"),
        "root_cause": item.get("properties", {}).get("root_cause"),
        "source_confidence": item.get("properties", {}).get("source_confidence"),
    }


def categories(values):
    if isinstance(values, list):
        return sorted({k for v in values for k in categories(v)})
    match = re.fullmatch(
        r"(?i)(?:external/cwe/)?(?:cwe[-_: ]?)?0*(\d{1,5})", str(values)
    )
    return ["CWE-" + str(int(match[1]))] if match else []


def constraints(data):
    from .metadata import redact

    if (
        not isinstance(data, dict)
        or len(data) > 32
        or any(type(x) not in (str, bool, int) for x in data.values())
        or redact(data) != data
    ):
        raise ValueError("Invalid preconditions")
    return {clean(k): clean(v) if isinstance(v, str) else v for k, v in data.items()}


def parse(data, source):
    out = []
    try:
        for r in records(data):
            if len(out) >= MAX_ROWS:
                raise ValueError("Too many entries")
            rule = clean(r.get("rule") or r.get("ruleId") or r.get("id"))
            path = r.get("path") or r.get("file") or r.get("location")
            line = r.get("line")
            if isinstance(path, dict):
                line, path = path.get("line"), path.get("path")
            if path is not None:
                path = safe_path(path)
            if line is not None and (
                type(line) is not int or not 1 <= line <= 2147483647
            ):
                raise ValueError("Invalid line number")
            level = clean(r.get("severity", "unknown")).lower()
            if level not in LEVELS:
                raise ValueError("Unsupported severity")
            from .evidence import cvss4

            metric = cvss4(r.get("cvss_vector"))
            confidence = r.get("source_confidence", r.get("confidence")) or "unknown"
            if confidence not in ("low", "medium", "high"):
                confidence = "unknown"
            cause = r.get("root_cause")
            if cause:
                cause = clean(cause)
                if not re.fullmatch("rg-[0-9a-f]{16}", cause):
                    cause = "rg-" + digest(cause.encode())[:16]
            # Do not retain message, excerpts, raw secrets or a scanner's verdict.
            identity = [rule, path, line]
            key = digest(json.dumps(identity, ensure_ascii=True).encode())[:16]
            anchor = r.get("fingerprint")
            if anchor:
                anchor = "producer:" + digest(clean(anchor).encode())
            if r.get("guard_id") and re.fullmatch("[a-f0-9]{16}", r["guard_id"]):
                anchor = "repoGuard:" + r["guard_id"]
            out.append(
                {
                    "id": key,
                    "cwe": categories(
                        [rule, r.get("cwe"), r.get("cwe_id"), r.get("other_cwe_ids")]
                    ),
                    "preconditions": constraints(r.get("preconditions", {})),
                    "prior_reasons": [
                        clean(v, 512) for v in array(r.get("prior_reasons", []))[:8]
                    ],
                    "previous_status": r.get("previous_status")
                    if r.get("previous_status")
                    in ("verified", "unsupported", "needs-review")
                    else None,
                    "was_suppressed": bool(r.get("was_suppressed")),
                    "anchor": anchor,
                    **{
                        k: clean(r[k], 1024)
                        for k in ("impact", "recommendation")
                        if r.get(k)
                    },
                    "rule": rule,
                    "path": path,
                    "line": line,
                    "severity": LEVELS[level],
                    "root_cause": cause or None,
                    "cvss4": metric,
                    "source_confidence": confidence,
                    "sources": [source],
                    "count": 1,
                    "status": "needs-review",
                }
            )
    except (
        TypeError,
        KeyError,
        ValueError,
        AttributeError,
        IndexError,
        RecursionError,
    ) as e:
        raise ValueError("Invalid JSON/SARIF or unsupported report fields") from e
    return out


def merge(rows):
    result = {}
    for item in rows:
        key = item["id"]
        if key not in result:
            result[key] = item
            continue
        row = result[key]
        if (row["rule"], row["path"]) != (item["rule"], item["path"]):
            raise ValueError("Conflicting fingerprint across rules or files")
        row["was_suppressed"] = bool(
            row.get("was_suppressed") or item.get("was_suppressed")
        )
        row["prior_reasons"] = sorted(
            set(row.get("prior_reasons", []) + item.get("prior_reasons", []))
        )[:8]
        if row.get("previous_status") != item.get("previous_status"):
            row["previous_status"] = None
        if row.get("root_cause") != item.get("root_cause"):
            row["root_cause"] = None
        if row.get("source_confidence") != item.get("source_confidence"):
            row["source_confidence"] = "unknown"
        row["cwe"] = sorted(set(row.get("cwe", []) + item.get("cwe", [])))
        if (
            row.get("preconditions") != item.get("preconditions")
            or row["line"] != item["line"]
        ):
            raise ValueError("Ambiguous producer fingerprint or preconditions")
        row["count"] += item["count"]
        row["sources"] = sorted(set(row["sources"] + item["sources"]))
        priority = ["unknown", "info", "low", "medium", "high", "critical"]
        row["severity"] = max([row["severity"], item["severity"]], key=priority.index)
    return sorted(result.values(), key=lambda r: r["id"])


def inspect(rows, rev, effort, base=None):
    files = {} if effort == "quick" else tree(rev)
    changes = None
    if base:
        changes = set(
            git("diff", "--no-renames", "--name-only", "-z", base, rev, "--")
            .decode(errors="replace")
            .split("\0")
        )
    lines = {}
    budget = 64 * 1024 * 1024
    for r in rows:
        path, n = r["path"], r["line"]
        state = "unchecked"
        if effort != "quick":
            if not path:
                state = "no-location"
            elif path not in files:
                state = "missing"
            elif effort == "standard":
                state = "file-present"
            elif n is None:
                state = "no-line"
            else:
                if path not in lines:
                    entry = files[path]
                    if entry[1] > min(budget, LIMIT):
                        lines[path] = None
                    else:
                        content = blob(entry)
                        budget -= len(content)
                        lines[path] = (
                            None
                            if b"\0" in content
                            else content.count(b"\n")
                            + int(bool(content) and not content.endswith(b"\n"))
                        )
                total = lines[path]
                state = (
                    "unread"
                    if total is None
                    else ("line-present" if n <= total else "line-missing")
                )
        r["location_check"] = state
        r["changed"] = path in changes if changes is not None and path else None
    return rows


def delta(before, after):
    old, new = ({r["id"]: r for r in rows} for rows in (before, after))
    fields = ("severity", "status", "location_check", "count")
    return {
        "added": sorted(new.keys() - old.keys()),
        "absent": sorted(old.keys() - new.keys()),
        "updated": sorted(
            k
            for k in old.keys() & new.keys()
            if any(old[k].get(f) != new[k].get(f) for f in fields)
        ),
    }
