"""Public, sanitized triage, deployment, coverage and decision artifacts."""

from . import __version__
from .inputs import digest
from .metadata import decision_reason


def latest_tests(patch):
    """A rerun supersedes only the same part, test command and contract."""
    return {
        (
            t["command"],
            t.get("part"),
            t.get("check_behavior"),
            tuple(t.get("contracts", [])),
        ): t
        for t in patch.get("regressions", [])
    }.values()


def test_passed(test):
    return (
        type(test.get("before")) is int
        and test.get("after") == 0
        and test.get("behavior") != "changed"
    )


def patch_state(run, row):
    fid = row["id"]
    patch = run.get("patch", {})
    reason = run.get("patch_messages", {}).get(fid, "")
    if row["status"] != "verified":
        return "unconfirmed"
    if fid in patch.get("order", []):
        if patch.get("decision") == "rejected":
            return "rejected"
        if patch.get("panel") == "reject":
            return "declined"
        tests = list(latest_tests(patch))
        auto = patch.get("automatic_tests", {})
        if auto.get("status") == "tested" or "after" in auto:
            tests.append(auto)
        if any(t.get("after") is None for t in tests):
            return "incomplete"
        if not all(test_passed(t) for t in tests):
            return "test-failed"
        if patch.get("panel") == "needs-review":
            return "incomplete"
        if not any(t.get("part") in (None, "ALL_SECURITY_FIXES.patch") for t in tests):
            return "untested"
        return patch.get("decision", "pending")
    if "HEAD" in reason:
        return "stale"
    if "Overlapping" in reason:
        return "conflict"
    if "Regression failed" in reason:
        return "test-failed"
    if "Combined" in reason:
        return "combined-withheld"
    if "declined" in reason:
        return "declined"
    return "incomplete" if reason else "pending"


def extra_reports(folder, run, write, save, md):
    rows = run["rows"]
    conditions = [
        "# Prasyarat deployment",
        "",
        f"Revisi {run['rev']}",
        "",
        "Berdasarkan fakta yang dinyatakan. Verifikasi lingkungan aktual tetap diperlukan.",
        "",
    ]
    priority = ["critical", "high", "medium", "low", "info", "unknown", "unrated"]
    triage = ["# Urutan tindak lanjut", "", f"Revisi {run['rev']}", ""]
    for r in sorted(
        rows,
        key=lambda r: (
            r["status"] != "verified",
            priority.index(r.get("assessed_severity", "unrated")),
            priority.index(r["severity"]),
        ),
    ):
        fid = r["id"]
        conditions.append(f"## {fid} · {r.get('deployment', 'unknown')}")
        ctx = run.get("context", {})
        for k, v in r.get("required", {}).items():
            actual = ctx.get("facts", {}).get(k, "belum diketahui")
            conditions.append(
                f"- {md(k)} · diperlukan {md(v)} · dinyatakan {md(actual)}"
            )
        if not r.get("conditions"):
            conditions.append("- Prasyarat tidak dicantumkan")
        conditions.append(
            f"- Lingkungan · {md(ctx.get('environment', 'belum diketahui'))}"
        )
        for fact in r.get("conditions", []):
            conditions.append(
                f"- {md(fact['key'])} · {fact['result']} · "
                + ", ".join(md(x["path"]) for x in fact["sources"])
            )
        conditions.append("")
        triage.append(
            f"- {fid} · {md(r['rule'])} · {r['status']} · {r.get('assessed_severity', 'unrated')} · sumber {r['severity']} · {decision_reason(r)}"
        )
    write(folder / "PRECONDITIONS.md", "\n".join(conditions) + "\n")
    write(folder / "TRIAGE.md", "\n".join(triage) + "\n")
    coverage = [
        "# Cakupan komponen",
        "",
        "Dihitung dari laporan yang tersedia. Angka file berasal dari inventaris Git.",
        "",
    ]
    check = run.get("scope_check", {})
    if check.get("sparse"):
        coverage.append("Checkout parsial. Cakupan tidak lengkap.")
    if not run["inputs"]:
        coverage.append("Tidak ada laporan masukan.")
    elif not rows:
        coverage.append("Laporan tanpa entri dalam cakupan.")
    for fid in check.get("unlocated", []):
        coverage.append(f"- Lokasi belum terkonfirmasi · {fid}")
    for fid in run["stamp"]["verification"]["incomplete"]:
        coverage.append(f"- Panel belum lengkap · {fid}")
    for name, c in sorted(run.get("components_review", {}).items()):
        coverage.append(
            f"- {md(name)} · file {c['files']} · keputusan {c['reviewed']}/{c['entries']} · dikecualikan {c['excluded']} · {c['reason']}"
        )
    write(folder / "COVERAGE.md", "\n".join(coverage) + "\n")
    patch = run.get("patch", {})
    notes = ["# Status usulan patch", ""]
    for r in rows:
        reason = run.get("patch_messages", {}).get(r["id"])
        if r["id"] in patch.get("order", []):
            reason = f"{patch['decision']} · panel {patch.get('panel', 'pending')}"
        elif not reason:
            reason = (
                "Menunggu usulan"
                if r["status"] == "verified"
                else "Belum terverifikasi"
            )
        notes.append(f"- {r['id']} · {patch_state(run, r)} · {md(reason)}")
    for p in run.get("panels", []):
        if p["kind"] == "patch" and p["result"] != "approve":
            for v in p["votes"]:
                if v.get("verdict") != "approve":
                    notes.append(
                        f"- {md(v['actor'])} · {md(v.get('evidence', 'Belum selesai'))}"
                    )
    if patch.get("reason"):
        notes.append(md(patch["reason"]))
    write(folder / "PATCH_STATUS.md", "\n".join(notes) + "\n")
    receipt = {
        "version": __version__,
        "run": run["id"],
        "revision": run["rev"],
        "base": run.get("base"),
        "inputs": run["inputs"],
        "policy": run.get("policy"),
        "ci": run.get("ci_result"),
        "tracking": run.get("tracking"),
        "legacy": run.get("legacy", []),
        "stamp": run.get("stamp"),
        "input_flags": run.get("input_flags", []),
        "citations": run.get("citations", {}),
        "resolutions": run.get("resolutions", {}),
        "conflicting_facts": run.get("conflicting_facts", []),
        "patch": patch.get("decision"),
        "patch_status": {r["id"]: patch_state(run, r) for r in rows},
        "supersedes": run.get("supersedes"),
        "patch_hashes": patch.get("files"),
        "coverage": run.get("coverage"),
        "verdicts": [
            {
                "id": r["id"],
                "status": r["status"],
                "level": r.get("assessed_severity"),
                "reviewers": [
                    {
                        "role": v["actor"],
                        "session": v.get("session"),
                        "vote": v["verdict"],
                        "severity": v.get("severity"),
                    }
                    for v in r.get("reviews", [])
                ],
            }
            for r in rows
        ],
    }
    receipt["documents"] = {
        n: digest((folder / n).read_bytes())
        for n in ("PRECONDITIONS.md", "TRIAGE.md", "COVERAGE.md", "PATCH_STATUS.md")
    }
    save(folder / "audit.json", receipt)
