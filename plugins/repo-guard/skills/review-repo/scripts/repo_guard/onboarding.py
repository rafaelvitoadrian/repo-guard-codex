"""Deterministic, read-only entry points. No execution of a user's free text."""

import re

MODES = (
    ("Scan Codebase", "arsitektur", "review arsitektur"),
    ("Scan Changes", "perubahan", "review perubahan"),
    ("Threat Model", "model ancaman"),
    ("CI Review", "review ci"),
    ("Vulnerability Triage", "triage", "triase", "triase laporan"),
    ("Suggest Patches", "usulan patch", "buat patch"),
)


def plan(request, available, has_reports):
    value = " ".join(request.casefold().split()).strip(" .!")
    value = re.sub(r"^(?:(?:jalankan|buka|run) )?repo guard\b", "", value).strip(" ,.-")
    if value in (
        "triase laporan di reports/",
        "triase laporan di reports/ secara lokal",
        "triase laporan di reports/ secara lokal. jangan gunakan --send",
        "triage reports",
        "triage reports/",
    ):
        value = "triase laporan"
    if value in ("menu", "tampilkan menu", "dan tampilkan menu"):
        value = ""
    choice = next(
        (
            i
            for i, labels in enumerate(MODES, 1)
            if value == str(i) or value in [label.casefold() for label in labels]
        ),
        None,
    )
    if value and not choice:
        raise ValueError(
            "Unknown mode. Use start for the menu or choose a mode numbered 1..6."
        )
    status = "Belum ada verifikasi temuan."
    if not has_reports:
        status += " Laporan belum tersedia di reports/. Tinjau arsitektur atau pilih laporan yang ada."
    actions = {
        1: "Tinjau arsitektur dan kontrol yang dideklarasikan.",
        2: "Pilih branch, PR, commit atau perubahan lokal dan tentukan revisi dasar.",
        3: "Tinjau aset dan batas kepercayaan. Gunakan interview untuk STRIDE.",
        4: "Periksa laporan yang sudah masuk Git dengan ci --require-reports.",
        5: "Pratinjau lokal dengan triage reports.",
        6: "Pilih run terverifikasi lewat history sebelum meminta usulan patch.",
    }
    if not available:
        for mode in (2, 4, 6):
            actions[mode] = (
                "Buka checkout Git yang memiliki commit sebelum melanjutkan."
            )
        actions[3] = "Tinjau aset dan batas kepercayaan secara manual tanpa Git."
    if not has_reports:
        actions[5] = (
            "Pilih berkas SARIF atau JSON untuk triase, atau tinjau arsitektur."
        )
    return {
        "mode": MODES[choice - 1][0] if choice else "menu",
        "options": []
        if choice
        else [f"{n}. {labels[0]}" for n, labels in enumerate(MODES, 1)],
        "next_step": actions.get(choice, "Pilih mode lewat nomor atau nama."),
        "verification": status,
        "scope": "metadata lokal",
        "model": "disabled until --send",
        "cost": "no model usage",
        "sent_fields": [],
    }
