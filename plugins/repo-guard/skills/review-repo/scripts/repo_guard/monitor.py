"""Script-free live view. Reload the same local file while a review is active."""

from html import escape

from .inputs import tree
from .metadata import redact
from .reports import write


def tiles(run):
    files = tree(run["rev"])
    named = {r.get("path") for r in run["rows"]}
    from collections import Counter

    result = {}
    folders = Counter()
    for k in sorted(files, key=lambda p: (p not in named, -files[p][1], p)):
        if len(files) <= 240 or k in named or len(result) < 180:
            result[k] = files[k][1]
        else:
            name = k.split("/")[0] + "/…" if "/" in k else "/…"
            folders[name] += files[k][1]
    for n, (name, size) in enumerate(folders.most_common()):
        group = name if n < 59 else "… other folders"
        result[group] = result.get(group, 0) + size
    return result


def render(run, path):
    progress = run.get("progress", {})
    stage = progress.get("stage", run["stage"])
    refresh = (
        '<meta http-equiv="refresh" content="2">'
        if stage in ("queued", "reviewing", "paused", "cancelling")
        else ""
    )

    def label(value):
        return escape(redact(str(value)))

    active = {}
    events = []
    tokens = 0
    unknown = 0
    for p in run.get("panels", []):
        for v in p["votes"]:
            u = v.get("usage") or {}
            tokens += u.get("input_tokens", 0) + u.get("output_tokens", 0)
            unknown += int(not u)
            if p["result"] == "running" and v["state"] not in (
                "done",
                "failed",
                "cancelled",
                "queued",
            ):
                for name in p.get("read", {}):
                    active.setdefault(name, []).append(v["actor"])
        for t, role, phase in p.get("timeline", []):
            events.append((t, f"{role} · {p['target']} · {phase}"))
    from .outcomes import effective

    labels = {}
    for row in run["rows"]:
        labels.setdefault(row["path"], []).append(
            f"{row['id']} · {effective(row)} · {row['status']}"
        )
    for p in run.get("panels", []):
        for name, (lo, hi) in p.get("ranges", {}).items():
            labels.setdefault(name, []).append(f"Context L{lo}–{hi}")
    grid = []
    for name, size in run.get("tiles", {}).items():
        detail = ", ".join(active.get(name, []))
        note = label(" · ".join(labels.get(name, [])))
        cls = "busy" if detail else ""
        grid.append(
            f'<details class="{cls}" style="flex-grow:{1 + size.bit_length()}"><summary>{label(name)} · {size:,} B {"◆" if note else ""}</summary>{label(detail or "idle")} {note}</details>'
        )
    feed = "".join(f"<li>{label(s)}</li>" for _, s in sorted(events, reverse=True)[:30])
    done = progress.get("completed", 0)
    total = progress.get("total", 0)
    write(
        path,
        f"""<!doctype html><html lang="id"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">{refresh}<title>Repo Guard · {label(stage)}</title>
<style>body{{color-scheme:light dark;background:Canvas;color:CanvasText;font:16px/1.55 system-ui;max-width:1280px;margin:4vw auto;padding:16px}}progress{{width:100%;accent-color:#209b88}}main{{display:grid;grid-template-columns:3fr 2fr;gap:32px}}section{{display:flex;flex-wrap:wrap;align-content:flex-start;gap:4px}}details{{flex-basis:9em;border:1px solid #718e99;padding:12px;border-radius:6px;font:14px monospace;overflow-wrap:anywhere}}.busy{{background:#00685f;color:white}}summary{{cursor:pointer}}li{{font-size:14px;margin-bottom:8px}}@media(max-width:750px){{main{{display:block}}}}</style>
<header>REPO GUARD / {run["rev"][:12]}</header><h1>{label(stage)} · {done}/{total} sesi</h1>
<progress value="{done}" max="{max(1, total)}"></progress>
<p>{progress.get("files", 0)} file · {progress.get("lines", 0)} baris konteks · {tokens} token dilaporkan · {unknown} sesi tanpa data penggunaan</p>
<p>Impor → Konteks → Panel → Laporan → Patch · <a href="report/VERIFIED.md">Buka hasil</a></p><main><div><h2>Peta file</h2><p>Hijau menandai konteks aktif. ◆ menandai bukti atau temuan. Folder besar diringkas.</p><section>{"".join(grid)}</section></div><div><h2>Aktivitas terbaru</h2><ol>{feed}</ol></div></main></html>""",
    )
