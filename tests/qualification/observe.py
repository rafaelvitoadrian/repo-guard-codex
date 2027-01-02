"""Collect sanitized metrics for the fixed synthetic case. Never invoke models or publish."""

import argparse
import hashlib
import json
import math
import re
from pathlib import Path

REVISION = "1bba2350216acff1fdbce1ce840cb5cbb686cbbc"
REPORT = "f7e162a071842daec1b649a54126a7e91314bccee07ef2ac38a3605051f50409"


def collect(folder, mode):
    folder = Path(folder)
    manifest = json.loads((folder / "integrity.json").read_text(encoding="utf-8"))
    if manifest.get("status") != "passed":
        raise ValueError("Report verification failed")

    def read(name):
        file = folder / name
        if file.is_symlink() or file.stat().st_size > 8 * 1024 * 1024:
            raise ValueError("Expected small local report")
        data = file.read_bytes()
        if hashlib.sha256(data).hexdigest() != manifest["sha256"].get(name):
            raise ValueError("Export checksum mismatch")
        return data.decode()

    run = json.loads(read("report.json"))
    if (
        run["rev"] != REVISION
        or run["inputs"] != [REPORT]
        or len(run["rows"]) != 1
        or run.get("sensitive")
    ):
        raise ValueError("Expected the fixed demo commit and SARIF only")
    row = run["rows"][0]
    if (row["rule"], row["path"], row["line"]) != ("DEMO-RETENTION", "sample.py", 3):
        raise ValueError("Unexpected case")
    panels = run.get("panels", [])
    if (
        len(panels) != 1
        or panels[0]["kind"] != "finding"
        or len(panels[0]["votes"]) != 3
        or run.get("attempts")
        or run.get("privacy_checks")
    ):
        raise ValueError(
            "Use an independent single triage with exactly three reviewers"
        )
    panel = panels[0]
    votes = panel["votes"]
    if any(v.get("reused") or v.get("rounds", 1) != 1 for v in votes):
        raise ValueError(
            "Repeated rounds or resumed sessions cannot be compared directly"
        )
    failures = sum(v["state"] != "done" or not v.get("session") for v in votes)
    if failures == 0 and len({v["session"] for v in votes}) != 3:
        raise ValueError("Non-independent sessions")
    models = {v.get("reported_model") for v in votes if v.get("reported_model")}
    reported = (
        next(iter(models))
        if len(models) == 1 and all(v.get("reported_model") for v in votes)
        else None
    )
    requested = panel.get("model")
    name_pattern = r"[A-Za-z0-9][A-Za-z0-9._:-]{0,179}"
    for name in [*models, requested, panel["provider"]]:
        pattern = name_pattern
        if panel["provider"] == "gateway" and name != panel["provider"]:
            pattern = rf"(?:[A-Za-z0-9][A-Za-z0-9._-]{{0,59}}/)?{name_pattern}"
        if name is not None and (
            not re.fullmatch(pattern, name)
            or re.search(r"(?:^|/)(sk-|gh[pousr]_|github_pat_)", name, re.IGNORECASE)
        ):
            raise ValueError("Unsafe provider or model identifier")
    for amount in (panel.get("actual_usd"), panel.get("estimated_usd")):
        if amount is not None and (
            type(amount) not in (float, int) or not math.isfinite(amount) or amount < 0
        ):
            raise ValueError("Biaya tidak valid")
    if panel.get("requested_mode", "auto") not in ("priority", "auto") or panel.get(
        "reasoning"
    ) not in (None, "low", "medium", "high"):
        raise ValueError("Mode tidak valid")
    usages = [v.get("usage") or {} for v in votes]
    counts = [u.get(k) for u in usages for k in ("input_tokens", "output_tokens")]
    known = all(type(n) is int and n >= 0 for n in counts)
    sarif = json.loads(read("results.sarif"))["runs"][0]["results"]
    lines = read("findings.jsonl").splitlines()
    table = read("REPORT.md").replace("\\-", "-")
    consistent = (
        len(lines) == len(sarif) == 1
        and json.loads(lines[0]) == row
        and sarif[0]["properties"]["status"] == row["status"]
        and sarif[0]["partialFingerprints"]["repoGuard/v1"] == row["id"]
        and any(row["id"] in s and row["status"] in s for s in table.splitlines())
    )
    return {
        "mode": mode,
        "version": run["stamp"]["plugin"],
        "revision": REVISION,
        "input_sha256": REPORT,
        "provider": panel["provider"],
        "model": reported or requested or "unknown",
        "model_source": "response"
        if reported
        else "request"
        if requested
        else "unknown",
        "duration_seconds": round(panel["finished"] - panel["started"], 3),
        "sessions": len(votes),
        "failed_sessions": failures,
        "tokens": sum(counts) if known else None,
        "estimated_usd": panel.get("estimated_usd"),
        "cost_usd": panel.get("actual_usd"),
        "cached_tokens": sum(u["cached_input_tokens"] for u in usages)
        if all(type(u.get("cached_input_tokens")) is int for u in usages)
        else None,
        "requested_mode": panel.get("requested_mode", "auto"),
        "reported_modes": sorted(
            {
                a["actual_mode"]
                for vote in votes
                for a in vote.get("requests", [])
                if a.get("actual_mode")
                in ("priority", "default", "standard", "flex", "scale")
            }
        ),
        "reasoning": panel.get("reasoning"),
        "cases": [
            {
                "id": "demo-retention",
                "status": row["status"],
                "regression": "not-run",
                "export_consistent": consistent,
            }
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report_directory", type=Path)
    parser.add_argument("--mode", choices=["live", "simulated"], required=True)
    args = parser.parse_args()
    result = collect(args.report_directory, args.mode)
    print(json.dumps(result, indent=2))
    if result["failed_sessions"] or not result["cases"][0]["export_consistent"]:
        raise SystemExit(2)
