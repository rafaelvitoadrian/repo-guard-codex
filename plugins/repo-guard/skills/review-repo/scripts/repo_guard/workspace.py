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
    model = dest / "interview.json"
    last = json.loads(model.read_text()) if model.is_file() else {}
    if last.get("environment") != env:
        last = {}
    asset = ask("Aset utama", last.get("asset", "belum diketahui"))
    boundary = ask("Batas kepercayaan", last.get("boundary", "belum diketahui"))
    comp = ask("Komponen utama", last.get("comp", "app"))
    deps = ask(
        "Dependensi, pisahkan dengan koma",
        ", ".join(current.get("components", {}).get(comp, [])) or "-",
    )
    answers = [
        (label, ask(question, last.get("answers", {}).get(label, "belum diketahui")))
        for label, question in QUESTIONS
    ]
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
        previous = dest / "THREAT_MODEL.md"
        write(
            previous,
            ((previous.read_text() + "\n---\n") if previous.exists() else "") + text,
        )
        save(
            model,
            {
                "environment": env,
                "asset": asset,
                "boundary": boundary,
                "comp": comp,
                "answers": dict(answers),
                "revision": rev,
            },
        )
        save(dest / "context.json", ctx)
        print(dest / "THREAT_MODEL.md")
