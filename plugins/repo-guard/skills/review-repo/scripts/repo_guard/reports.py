"""Render local reports. Keep GitHub summaries free from report-supplied text."""

import json
import os
import re
import tempfile
from collections import Counter
from html import escape
from pathlib import Path

from .metadata import redact, sarif


def write(path, text):
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as tmp:
        tmp.write(text)
    os.replace(tmp.name, path)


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
    if run.get("policy"):
        parts.append(
            f"Policy {run['policy']['threshold']} · {len(run['policy']['blocked'])} entri melewati batas"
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
    folder = Path(folder)
    if folder.is_symlink() or (
        not folder.is_absolute() and any(p.is_symlink() for p in folder.parents)
    ):
        raise ValueError("Refusing symlink in report destination")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    fields = [
        "ID",
        "Aturan",
        "Lokasi",
        "Level",
        "Lokasi di Git",
        "Status",
        "Jumlah",
        "File berubah",
        "Deployment",
    ]
    table = [
        [
            r["id"],
            r["rule"],
            location(r),
            r["severity"],
            r["location_check"],
            r["status"],
            r["count"],
            {True: "ya", False: "tidak", None: "—"}[r["changed"]],
            r.get("deployment", "unknown"),
        ]
        for r in run["rows"]
    ]
    patch = run.get("patch")
    if patch:
        ptext = f"Patch · {patch['state']} · {len(patch['files']) - 1} bagian · {patch['decision']}"
    else:
        ptext = "Belum ada paket patch"
    lines = [
        summary(run),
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
    if evidence:
        lines += ["", "## Catatan verifikasi", ""] + ["- " + md(x) for x in evidence]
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
