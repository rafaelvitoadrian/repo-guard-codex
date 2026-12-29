"""Local context discovery and a guided STRIDE interview."""

import json
import tempfile
from pathlib import Path

from . import runs
from .inputs import clean, commit
from .metadata import context, redact
from .quality import discover
from .reports import md, save, write

QUESTIONS = [
    ("Spoofing", "Cara memverifikasi identitas"),
    ("Tampering", "Kontrol integritas perubahan"),
    ("Repudiation", "Pencatatan aktivitas dan pemilik log"),
    ("Information disclosure", "Batas akses data sensitif"),
    ("Denial of service", "Batas sumber daya dan pemulihan"),
    ("Elevation of privilege", "Pemeriksaan izin dan peran"),
]


def interview(args):
    rev = commit(args.ref)
    hints = discover(rev)
    print(json.dumps(hints, ensure_ascii=True, indent=2))
    if args.command == "discover":
        return

    def ask(question, default="belum diketahui"):
        return clean(input(question + " [" + default + "] > ").strip() or default)

    dest = runs.root()
    current = context(dest / "context.json") if (dest / "context.json").exists() else {}
    print("Isi fakta dan bukti singkat. Jangan masukkan kredensial.")
    env = ask("Lingkungan", current.get("environment", "local"))
    asset = ask("Aset utama")
    boundary = ask("Batas kepercayaan")
    comp = ask("Komponen utama", "app")
    deps = ask("Dependensi, pisahkan dengan koma", "-")
    answers = [(label, ask(question)) for label, question in QUESTIONS]
    ctx = dict(
        current,
        environment=env,
        notes=f"Aset {asset} · Batas {boundary}",
        components={
            **current.get("components", {}),
            comp: [] if deps == "-" else [v.strip() for v in deps.split(",")],
        },
    )
    if any(redact(answer) != answer for _, answer in answers):
        raise ValueError("Remove credentials before saving")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "context.json"
        save(path, ctx)
        ctx = context(path)
    lines = [
        "# Model ancaman",
        "",
        f"Revisi {rev} · {md(env)}",
        "",
        f"Aset · {md(asset)}",
        f"Batas · {md(boundary)}",
        f"Komponen · {md(comp)} → {md(deps)}",
        "",
        "## STRIDE · jawaban pengguna",
        "",
    ]
    lines.extend(f"- **{label}** · {md(answer)}" for label, answer in answers)
    text = "\n".join(lines) + "\n"
    print(text)
    if args.save:
        dest.mkdir(mode=0o700, parents=True, exist_ok=True)
        write(dest / "THREAT_MODEL.md", text)
        save(dest / "context.json", ctx)
        print(dest / "THREAT_MODEL.md")
