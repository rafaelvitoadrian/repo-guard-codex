"""Bounded PR summaries. Never copy report text, test output or reviewer narratives."""

import os
import re
from collections import Counter

from .artifacts import latest_tests, patch_state, test_passed

SYNTHETIC = (
    "Uji sintetis Repo Guard · suara reviewer simulasi. Hanya untuk validasi alur PR."
)


def destination():
    slug = os.getenv("GITHUB_REPOSITORY", "")
    run_id = os.getenv("GITHUB_RUN_ID", "")
    if (
        os.getenv("GITHUB_ACTIONS") == "true"
        and re.fullmatch(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+", slug)
        and re.fullmatch(r"[0-9]{1,24}", run_id)
    ):
        return f"[Workflow dan artefak yang tersedia](https://github.com/{slug}/actions/runs/{run_id})"
    return "Lihat REPORT.md dan PATCH_STATUS.md di direktori hasil lokal."


def test_summary(patch):
    tests = list(latest_tests(patch))
    auto = patch.get("automatic_tests", {})
    if auto.get("status") == "tested":
        tests.append(auto)
    if not tests:
        return "Tes belum dijalankan. Cakupan belum diukur."
    measured = []
    for t in tests:
        if t.get("part") not in (None, "ALL_SECURITY_FIXES.patch"):
            continue
        coverage = t.get("line_coverage") or t.get("coverage") or {}
        if (
            all(type(coverage.get(k)) is int for k in ("executed", "added"))
            and coverage["added"] > 0
        ):
            measured.append(f"{coverage['executed']}/{coverage['added']}")
    coverage = " · ".join(measured[:5]) if measured else "belum diukur"
    return f"Tes lulus {sum(map(test_passed, tests))}/{len(tests)} · cakupan baris tambahan pada paket {coverage}."


def summary(run, verified, shown):
    policy = run["policy"]
    blocked = len(policy["blocked"])
    legacy = len(run.get("legacy", []))
    added = set(run["delta"]["added"])
    new = sum(row["id"] in added for row in run["rows"])
    recurring = len(run["rows"]) - new if verified else len(run["rows"]) - new - legacy
    tracking = run.get("tracking", {})
    counts = run.get("feedback_counts", {})
    status = "blocked" if blocked else "passed"
    stage = "review terverifikasi" if verified else "pemeriksaan metadata"
    threshold = policy["threshold"]
    decision = (
        "ambang dinonaktifkan"
        if threshold == "off"
        else f"ambang {threshold} · confidence minimum {policy.get('minimum', 'any')}"
    )
    gate_source = "severity hasil review" if verified else "severity laporan"
    lines = [
        f"**Repo Guard · {stage} · {status}**",
        f"Gate berdasarkan {gate_source} · {decision} · {blocked} memblokir.",
        f"{new} baru · {max(0, recurring)} ditinjau ulang · {legacy} lama di luar gate · {len(tracking.get('held', []))} masih dipantau.",
        f"{shown} komentar inline · {len(run['rows']) - shown} di luar komentar inline (batas 20, hanya baris yang ditambahkan).",
    ]
    if verified:
        lines.append(
            f"{len(run['rows'])} terverifikasi · {counts.get('unsupported', 0)} tidak didukung."
        )
        patch = run.get("patch", {})
        if patch or run.get("patch_messages"):
            statuses = Counter(patch_state(run, r) for r in run["rows"])
            lines.append(
                "Patch · "
                + " · ".join(f"{state} {n}" for state, n in sorted(statuses.items()))
            )
            lines.append(test_summary(patch))
        else:
            lines.append("Tahap ini belum menghasilkan paket patch.")
    lines.append(destination())
    if run.get("synthetic"):
        lines.insert(0, SYNTHETIC)
    return "\n\n".join(lines)


def label(planned):
    for item in planned:
        item["body"] = SYNTHETIC + "\n\n" + item["body"]
