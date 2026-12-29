"""Compare two sanitized observations without contacting providers or reading source."""

import argparse
import json
import math
import re
from pathlib import Path


def observations(doc):
    if not re.fullmatch(
        r"(?:[a-f0-9]{40}|[a-f0-9]{64})", doc["revision"]
    ) or not re.fullmatch(r"[a-f0-9]{64}", doc["input_sha256"]):
        raise ValueError("Missing exact revision or report digest")
    if (
        any(
            not isinstance(doc.get(k), str) or not doc[k].strip()
            for k in ("version", "provider", "model")
        )
        or not doc["cases"]
    ):
        raise ValueError("Missing model or cases")
    if doc["mode"] not in ("simulated", "live"):
        raise ValueError("Specify simulated or live")
    if doc.get("failed_sessions", 0):
        raise ValueError("Incomplete provider sessions are not comparison evidence")
    if doc["mode"] == "live" and (
        set(doc["revision"]) == {"0"} or set(doc["input_sha256"]) == {"0"}
    ):
        raise ValueError("Live observations must not contain template hashes")
    cases = {}
    for entry in doc["cases"]:
        key = entry["id"]
        if key in cases or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", key):
            raise ValueError("Duplicate or invalid case ID")
        if entry["status"] not in ("verified", "needs-review", "unsupported"):
            raise ValueError("Invalid decision")
        if (
            entry["regression"] not in ("pass", "fail", "not-run")
            or type(entry["export_consistent"]) is not bool
        ):
            raise ValueError("Missing regression or export comparison")
        cases[key] = entry
    for k in ("duration_seconds", "tokens", "cost_usd"):
        value = doc[k]
        if value is not None and (
            type(value) not in (int, float) or not math.isfinite(value) or value < 0
        ):
            raise ValueError("Use null for an unknown measurement")
    return cases


def compare(a, b):
    first, second = observations(a), observations(b)
    if (
        any(a[k] != b[k] for k in ("revision", "input_sha256", "mode"))
        or first.keys() != second.keys()
    ):
        raise ValueError("Different revision, reports, test mode or cases")
    result = {"mode": a["mode"], "total": len(first)}
    result["differences"] = {
        metric: sorted(k for k, v in first.items() if v[metric] != second[k][metric])
        for metric in ("status", "regression", "export_consistent")
    }
    result["matching_decisions"] = len(first) - len(result["differences"]["status"])
    for name, doc, cases in (("first", a, first), ("second", b, second)):
        result[name] = {
            k: doc[k]
            for k in (
                "version",
                "provider",
                "model",
                "duration_seconds",
                "tokens",
                "cost_usd",
            )
        }
        result[name].update(
            pending=sum(v["status"] == "needs-review" for v in cases.values()),
            untested=sum(v["regression"] == "not-run" for v in cases.values()),
            failed=sum(v["regression"] == "fail" for v in cases.values()),
            inconsistent=sum(not v["export_consistent"] for v in cases.values()),
        )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", nargs=2, type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            compare(
                *(json.loads(p.read_text(encoding="utf-8")) for p in args.observations)
            ),
            indent=2,
        )
    )
