"""Render local reports. Keep GitHub summaries free from report-supplied text."""

import json
import os
import re
import tempfile
from collections import Counter
from html import escape
from pathlib import Path

from . import __version__
from .metadata import redact, sarif


def write(path, text):
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as tmp:
            temp_path = Path(tmp.name)
            tmp.write(text)
        os.replace(temp_path, path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def save(path, value):
    write(path, json.dumps(value, indent=2, ensure_ascii=True) + "\n")


def location(r):
    return (r["path"] or "—") + (f":{r['line']}" if r["line"] else "")


def counts(run):
    rows = run["rows"]
    verified = sum(r["status"] == "verified" for r in rows)
    return [
        ("Laporan", len(run["inputs"])),
        ("Entri unik", len(rows)),
        ("Duplikat", sum(r["count"] - 1 for r in rows)),
        ("Terverifikasi", verified),
        ("Perlu review", sum(r["status"] == "needs-review" for r in rows)),
    ]


def summary(run):
    parts = ["# Repo Guard", "", f"Commit `{run['rev']}` · {run['effort']}", ""]
    parts += [f"- {label} **{n}**" for label, n in counts(run)]
    if "legacy" in run:
        parts.append(f"- Temuan lama di luar gate **{len(run['legacy'])}**")
    if run.get("delta") is not None:
        d = run["delta"]
        parts += [
            "",
            f"Baru **{len(d['added'])}** · Tidak muncul lagi **{len(d['absent'])}** · Berubah **{len(d['updated'])}**",
            "Entri yang hilang dari laporan belum tentu sudah diperbaiki.",
        ]
    if run.get("base"):
        parts.append(
            f"Entri pada file yang berubah **{sum(r['changed'] is True for r in run['rows'])}**"
        )
    for name, n in sorted(Counter(r["location_check"] for r in run["rows"]).items()):
        parts.append(f"- {name} **{n}**")
    if run.get("coverage"):
        c = run["coverage"]
        parts.append(
            f"Cakupan {c['total']} entri · lokasi cocok {c['located']} · ≥2 reviewer {c['reviewed']} · sepakat {c['decided']} · kelompok penyebab {len(run.get('cause_groups', {}))}"
        )
    if run.get("reverification"):
        check = run["reverification"]
        pending = sum(bool(r.get("recheck", {}).get("pending")) for r in run["rows"])
        parts.append(
            f"Verifikasi ulang · {len(check['matched'])} cocok · {pending} menunggu · {len(check['absent'])} tidak muncul"
        )
    if run.get("tracking"):
        parts.append(
            f"Riwayat PR · {len(run['tracking']['held'])} dipertahankan · {len(run['tracking']['changed_requires_review'])} perlu diperiksa lagi"
        )
    if run.get("policy"):
        parts.append(
            f"Policy {run['policy']['threshold']} / {run['policy'].get('minimum', 'any')} · {len(run['policy']['blocked'])} entri melewati batas"
        )
    if not run["inputs"]:
        parts += ["", "**Tidak ada laporan untuk diperiksa.**"]
    parts += [
        "",
        "Pemeriksaan lokasi hanya mencocokkan metadata. Hasil kosong tidak menjamin kode aman.",
        "",
    ]
    return "\n".join(parts)


def md(s):
    return re.sub(r"([\`*_{}\[\]()#+.!|~@\-])", r"\\\1", escape(str(s)))


def export(folder, run):
    run = redact(run)
    from .outcomes import completeness, effective, narrative, verified

    confirmed = list(verified(run))
    health = completeness(run)
    run["stamp"] = {
        "plugin": __version__,
        "mode": run.get("mode", "metadata"),
        "effort": run["effort"],
        "change_effort": run.get("change_effort"),
        "scope_check": run.get("scope_check", {}),
        "revision": run["rev"],
        "verified": len(confirmed),
        "verification": health,
        "severity": dict(Counter(r["severity"] for r in confirmed)),
        "pending": sum(
            r["status"] == "needs-review" and r["id"] not in run.get("legacy", [])
            for r in run["rows"]
        ),
        "legacy": len(run.get("legacy", [])),
        "complete": bool(run["inputs"])
        and not health["incomplete"]
        and all(
            r["status"] in ("verified", "unsupported")
            or r["id"] in run.get("legacy", [])
            for r in run["rows"]
        ),
    }
    folder = Path(folder)
    if folder.is_symlink() or (
        not folder.is_absolute() and any(p.is_symlink() for p in folder.parents)
    ):
        raise ValueError("Refusing symlink in report destination")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    save(folder / "integrity.json", {"status": "pending", "revision": run["rev"]})
    ignore = folder / ".gitignore"
    if not ignore.exists():
        write(ignore, "*\n")
    fields = [
        "ID",
        "Aturan",
        "Lokasi",
        "Level",
        "Lokasi di Git",
        "Status",
        "Jumlah",
        "File berubah",
        "CVSS 4.0",
        "Severity reviewer",
        "Deployment",
        "Rigor",
        "Keyakinan review",
        "Prioritas",
        "Penyebab",
    ]
    table = [
        [
            r["id"],
            r["rule"],
            location(r),
            effective(r),
            r["location_check"],
            r["status"],
            r["count"],
            {True: "ya", False: "tidak", None: "—"}[r["changed"]],
            (r.get("cvss4") or {}).get("score", "—"),
            ", ".join(r.get("reviewer_severities", [])) or "—",
            r.get("deployment", "unknown"),
            r.get("rigor", "—"),
            r.get("confidence", "—"),
            r.get("assessed_severity", "—"),
            r.get("root_cause") or "—",
        ]
        for r in run["rows"]
    ]
    patch = run.get("patch")
    if patch:
        patch_notes(folder, run)
        ptext = f"Patch · {patch['state']} · {len(patch['files']) - 1} bagian · {patch['decision']}"
    else:
        ptext = "Belum ada paket patch"
    lines = [
        summary(run),
        "[Triase](TRIAGE.md) · [Cakupan](COVERAGE.md) · [Prasyarat](PRECONDITIONS.md) · [Usulan patch](PATCH_STATUS.md) · [Audit](audit.json)",
        "",
        ptext,
        "",
        "| " + " | ".join(fields) + " |",
        "|" + "---|" * len(fields),
    ]
    lines.extend("| " + " | ".join(map(md, row)) + " |" for row in table)
    evidence = []
    for item in run["rows"]:
        for v in item.get("reviews", []):
            evidence.append(
                f"{item['id']} · {v['actor']} · {v['verdict']} · {v['evidence']}"
            )
    for panel in run.get("panels", []):
        evidence.append(f"{panel['kind']} · {panel['target']} · {panel['result']}")
        for vote in panel["votes"]:
            evidence.append(
                f"{vote['actor']} · {vote.get('verdict', '-')} · {vote.get('usage') or 'usage unavailable'}"
            )
    if patch:
        lines += ["", "[Indeks patch dan hasil regresi](PATCH_INDEX.md)"]
    if run.get("cause_groups"):
        lines += ["", "## Kelompok penyebab", ""] + [
            f"- {k} · " + ", ".join(ids) for k, ids in run["cause_groups"].items()
        ]
    if evidence:
        lines += ["", "## Catatan verifikasi", ""] + ["- " + md(x) for x in evidence]
    save(folder / "verified.json", {"stamp": run["stamp"], "rows": confirmed})
    write(
        folder / "verified.jsonl",
        "".join(json.dumps(r, ensure_ascii=True) + "\n" for r in confirmed),
    )
    save(folder / "verified.sarif", sarif(dict(run, rows=confirmed)))
    write(
        folder / "VERIFIED.md",
        "\n".join(
            [
                "# Terverifikasi",
                f"Commit {run['rev']} · {len(confirmed)} terverifikasi · {run['stamp']['pending']} menunggu",
                "",
            ]
            + narrative(run, confirmed, md, location)
        )
        + "\n",
    )
    write(
        folder / "patches.jsonl",
        "".join(
            json.dumps(item, sort_keys=True) + "\n" for item in run.get("attempts", [])
        ),
    )
    from .artifacts import extra_reports

    extra_reports(folder, run, write, save, md)
    save(folder / "results.sarif", sarif(run))
    write(
        folder / "findings.jsonl",
        "".join(json.dumps(r, ensure_ascii=True) + "\n" for r in run["rows"]),
    )
    save(folder / "report.json", run)
    save(folder / "findings.json", run["rows"])
    write(folder / "REPORT.md", "\n".join(lines) + "\n")
    cards = "".join(f"<div>{k}<strong>{v}</strong></div>" for k, v in counts(run))
    header = "".join(f"<th>{f}</th>" for f in fields)
    body = "".join(
        "<tr>" + "".join(f"<td>{escape(str(cell))}</td>" for cell in row) + "</tr>"
        for row in table
    )
    notes = "".join(f"<p>{escape(note)}</p>" for note in evidence)
    extra = "<br>".join(
        escape(line.replace("**", ""))
        for line in summary(run).splitlines()[4 + len(counts(run)) :]
        if line
    )
    write(
        folder / "index.html",
        f"""<!doctype html>
<html lang="id"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Repo Guard · {run["id"]}</title>
<style>
body{{margin:4vw auto;max-width:1200px;padding:0 4vw;color:#152f40;background:#f5f8fa;font:16px/1.55 system-ui;overflow-wrap:anywhere}}
h1{{line-height:1.1;letter-spacing:-1px}} section{{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px;margin:28px 0}}
section div{{background:#153b49;color:#fff;padding:18px;border-radius:12px}} strong{{display:block;color:#88f2ca;font-size:30px}}
article{{overflow:auto;background:white;border-radius:10px}} table{{width:100%;border-collapse:collapse;text-align:left;font-size:14px}}
td,th{{padding:12px;border-bottom:1px solid #e5ecee;min-width:80px}}th{{background:#dfedee}}p{{color:#395463}}
</style><main><b>REPO GUARD / {run["effort"].upper()}</b><h1>Hasil review</h1>
<code>{run["rev"]} · {run["id"]}</code><section>{cards}</section><p>{extra}</p>
<h2>{ptext}</h2><article><table><thead><tr>{header}</tr></thead><tbody>{body}</tbody></table></article>{notes}</main></html>""",
    )

    from .inputs import digest
    from .metadata import SECRET

    files = {}
    for entry in sorted(folder.iterdir()):
        if (
            entry.name in (".gitignore", "integrity.json")
            or entry.is_dir()
            or entry.name.startswith(".repo-guard")
        ):
            continue
        if entry.is_symlink():
            raise ValueError("Linked report output")
        raw = entry.read_bytes()
        if SECRET.search(raw.decode().replace("[REDACTED]", "")):
            save(
                folder / "integrity.json", {"status": "failed", "revision": run["rev"]}
            )
            raise ValueError("Potential residual credential in report output")
        files[entry.name] = digest(raw)
    save(
        folder / "integrity.json",
        {
            "status": "passed",
            "check": "known credential patterns",
            "sha256": files,
            "stamp": run["stamp"],
        },
    )


def patch_notes(folder, run):
    from .artifacts import patch_state

    patch = run["patch"]
    rows = {r["id"]: r for r in run["rows"]}
    names = sorted(n for n in patch["files"] if n.startswith("SEC-"))
    lines = [
        "# Indeks patch",
        "",
        f"Revisi `{run['rev']}` · panel {patch.get('panel', 'pending')} · keputusan {patch['decision']}",
        "",
        "Gunakan paket gabungan atau ikuti urutan bagian di bawah. Simpan diff asli secara privat.",
        "",
        f"ALL_SECURITY_FIXES.patch · `{patch['files']['ALL_SECURITY_FIXES.patch']}`",
        "",
    ]
    for i, (name, fid) in enumerate(zip(names, patch["order"]), 1):
        row = rows[fid]
        note = name.replace(".patch", ".md")
        attempt = next(
            (
                a
                for a in run.get("attempts", [])
                if a.get("sha256") == patch["files"][name]
            ),
            {},
        )
        result = attempt.get("test", {})
        label = (
            f"tes otomatis {result['before']} → {result['after']}"
            if result.get("status") == "tested"
            else "tanpa tes otomatis"
        )
        lines.append(
            f"{i}. [{name}]({note}) · {fid} · {label} · {patch_state(run, row)}"
        )
        detail = [
            f"# {name}",
            "",
            f"Bagian {i} · {fid} · {patch_state(run, row)} · {md(row['rule'])} · {md(location(row))}",
            "",
            f"SHA-256 `{patch['files'][name]}`",
            "Tes otomatis · "
            + md(
                next(
                    (
                        a.get("test", {})
                        for a in run.get("attempts", [])
                        if a.get("sha256") == patch["files"][name]
                    ),
                    "belum diukur",
                )
            ),
            "",
            f"Status {row['status']} · keyakinan {row.get('confidence', '—')}",
            "Usulan ini belum diterapkan. Periksa cakupan tes dan hasil review sebelum menerima.",
            "",
        ]
        for test in patch.get("regressions", []):
            if test.get("part") == name:
                coverage = test.get("line_coverage", {})
                if coverage.get("status") == "measured":
                    detail.append(
                        f"Baris tambahan yang dijalankan · {coverage['executed']}/{coverage['added']}"
                    )
                else:
                    detail.append("Cakupan baris belum diukur")
                detail.append(
                    f"Tes setelah bagian ini · {test['after']} · perubahan output {test.get('behavior', 'tidak diukur')}"
                )
        detail.extend("- " + md(v["evidence"]) for v in row.get("reviews", []))
        detail += [
            "",
            "Untuk membatalkan, gunakan git apply -R pada salinan kerja dalam urutan terbalik.",
            "",
            "[Status paket dan hasil tes](PATCH_INDEX.md)",
        ]
        write(folder / note, "\n".join(detail) + "\n")
    lines += ["", "## Tes paket", ""]
    tests = []
    auto = patch.get("automatic_tests", {})
    if auto.get("status") == "tested":
        tests.append(("otomatis", auto))
    tests.extend(
        ("manual · " + (t.get("part") or "gabungan"), t)
        for t in patch.get("regressions", [])
    )
    for label, t in tests:
        elapsed = (
            str(t["elapsed_seconds"]) + " s"
            if "elapsed_seconds" in t
            else "durasi tidak dicatat"
        )
        lines.append(
            f"- {md(label)} · {t['command'][:12]} · sebelum {t['before']} · sesudah {t['after']} · {elapsed}"
        )
    if not tests:
        lines.append("Belum dijalankan")
    write(folder / "PATCH_INDEX.md", "\n".join(lines) + "\n")
