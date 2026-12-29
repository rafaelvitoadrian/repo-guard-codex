"""Public, sanitized triage, deployment, coverage and decision artifacts."""

from .inputs import digest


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
        for k, v in ctx.get("requires", {}).get(r["rule"], {}).items():
            actual = ctx.get("facts", {}).get(k, "belum diketahui")
            conditions.append(
                f"- {md(k)} · diperlukan {md(v)} · dinyatakan {md(actual)}"
            )
        for fact in r.get("conditions", []):
            conditions.append(
                f"- {md(fact['key'])} · {fact['result']} · "
                + ", ".join(md(x["path"]) for x in fact["sources"])
            )
        conditions.append("")
        triage.append(
            f"- {fid} · {md(r['rule'])} · {r['status']} · {r.get('assessed_severity', 'unrated')} · sumber {r['severity']}"
        )
    write(folder / "PRECONDITIONS.md", "\n".join(conditions) + "\n")
    write(folder / "TRIAGE.md", "\n".join(triage) + "\n")
    coverage = [
        "# Cakupan komponen",
        "",
        "Dihitung dari laporan yang tersedia. Angka file berasal dari inventaris Git.",
        "",
    ]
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
        notes.append(f"- {r['id']} · {md(reason)}")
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
        "version": "7.0.0",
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
