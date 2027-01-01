"""Dashboard WSGI baca-saja. Hanya operator lokal yang menulis ringkasan."""

from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from html import escape
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import time
from urllib.parse import parse_qs

from .inputs import git, local
from .metadata import redact

STATES = ("verified", "needs-review", "unsupported")
LIMIT = 100


def config(filename):
    path = Path(filename)
    if not path.is_absolute() or path.parent.resolve() != path.parent:
        raise ValueError("Gunakan jalur absolut di direktori privat")
    if os.name == "posix" and path.parent.stat().st_mode & 0o077:
        raise ValueError("Direktori dashboard harus privat (0700)")
    projects = json.loads(local(path))
    if (
        not isinstance(projects, dict)
        or len(projects) > LIMIT
        or redact(projects) != projects
    ):
        raise ValueError("Periksa konfigurasi proyek")
    for name, p in projects.items():
        if (
            not isinstance(p, dict)
            or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", name)
            or set(p) - {"root", "readers", "days", "metrics"}
            or not Path(p["root"]).is_absolute()
            or type(p["days"]) is not int
            or not 1 <= p["days"] <= 90
            or not isinstance(p["readers"], list)
            or not all(isinstance(u, str) and u.strip() for u in p["readers"])
            or type(p.get("metrics", False)) is not bool
        ):
            raise ValueError("Periksa kebijakan dashboard")
    db = path.with_suffix(".sqlite3")
    if db == path or db.is_symlink():
        raise ValueError("Lokasi basis data tidak valid")
    return projects, db


def identity(p):
    from .inputs import digest

    return digest(p["root"].encode())


def count(run):
    totals = Counter(r["status"] for r in run["rows"])
    if totals.keys() - set(STATES):
        raise ValueError("Status tidak dikenali")
    return {key: totals[key] for key in STATES}


def metrics(run):
    from .lifecycle import stats

    usage = stats(run)
    durations = [m["duration_seconds"] for m in usage["model_panels"]]
    values = {
        "reviews": 1,
        "failures": usage["failed"],
        "tokens": usage["known_tokens"],
        "unknown": usage["unknown_usage"],
        "seconds": sum(t for t in durations if t is not None),
        "unknown_duration": durations.count(None),
        **count(run),
    }
    if any(
        type(v) not in (float, int) or not math.isfinite(v) or v < 0
        for v in values.values()
    ):
        raise ValueError("Metrik tidak valid")
    return values


def update(filename, project, run=None, purge=False):
    projects, db = config(filename)
    if project not in projects and not purge:
        raise ValueError("Proyek tidak disetujui")
    now = int(time.time())
    with closing(sqlite3.connect(db, timeout=5)) as conn, conn:
        conn.execute("PRAGMA secure_delete=ON")
        conn.execute("""CREATE TABLE IF NOT EXISTS reviews(
            project TEXT, source TEXT, journal TEXT, created REAL, synced INTEGER,
            revision TEXT, counts TEXT, metrics TEXT, PRIMARY KEY(project,journal))""")
        if purge:
            conn.execute("DELETE FROM reviews WHERE project=?", (project,))
            return
        p = projects[project]
        key = identity(p)
        cutoff = now - p["days"] * 86400
        conn.execute(
            "DELETE FROM reviews WHERE project=? AND (source!=? OR created<?)",
            (project, key, cutoff),
        )
        if not p.get("metrics"):
            conn.execute("UPDATE reviews SET metrics=NULL WHERE project=?", (project,))
        if run is None:
            return
        if Path(git("rev-parse", "--show-toplevel").decode().strip()).resolve() != Path(
            p["root"]
        ):
            raise ValueError("Repositori berbeda dari konfigurasi")
        if (
            run["stage"] != "complete"
            or run.get("sensitive")
            or not re.fullmatch(r"[0-9a-f]{40,64}", run["rev"])
            or not re.fullmatch(r"\d{8}T\d{12}Z-[a-f0-9]{6}", run["id"])
        ):
            raise ValueError("Pilih jurnal Git lengkap tanpa temuan sensitif")
        created = (
            datetime.strptime(run["id"].split("-")[0], "%Y%m%dT%H%M%S%fZ")
            .replace(tzinfo=timezone.utc)
            .timestamp()
        )
        if not cutoff <= created < now + 1:
            raise ValueError("Jurnal di luar masa retensi")
        values = json.dumps(metrics(run)) if p.get("metrics") else None
        conn.execute(
            "INSERT OR REPLACE INTO reviews VALUES(?,?,?,?,?,?,?,?)",
            (
                project,
                key,
                run["id"],
                created,
                now,
                run["rev"],
                json.dumps(count(run)),
                values,
            ),
        )


def command(args):
    from . import runs

    try:
        run = runs.read(args.sync) if args.sync else None
        update(args.config, args.project, run, args.purge)
    except sqlite3.Error as e:
        raise ValueError(
            "Penyimpanan dashboard gagal. Periksa izin dan ruang disk."
        ) from e
    print("Dashboard diperbarui")


def visible(filename, user, query):
    projects, db = config(filename)
    filters = parse_qs(query, max_num_fields=4)
    project = filters.get("project", [""])[0]
    status = filters.get("status", [""])[0]
    detail = filters.get("report", [""])[0]
    journal = filters.get("journal", [""])[0]
    names = sorted(n for n, p in projects.items() if user in p["readers"])
    rows, total = [], Counter()
    if db.exists() and names:
        with closing(
            sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=2)
        ) as conn:
            for name in names:
                if project and project != name or detail and detail != name:
                    continue
                p = projects[name]
                params = (name, identity(p), time.time() - p["days"] * 86400)
                scope = " FROM reviews WHERE project=? AND source=? AND created>=?"
                if detail:
                    scope += " AND journal=?"
                    params += (journal,)
                row = conn.execute(
                    "SELECT revision,synced,counts,journal"
                    + scope
                    + " ORDER BY journal DESC LIMIT 1",
                    params,
                ).fetchone()
                if not row:
                    continue
                revision, synced, counters, key = row
                counts = json.loads(counters)
                if status and not counts.get(status):
                    continue
                rows.append(
                    (
                        name,
                        revision,
                        datetime.fromtimestamp(synced, timezone.utc),
                        counts,
                        key,
                    )
                )
                if p.get("metrics"):
                    for (metric,) in conn.execute(
                        "SELECT metrics" + scope + " AND metrics IS NOT NULL", params
                    ):
                        total.update(json.loads(metric))
    return names, project, status, detail, rows, total


STYLE = """
:root{color-scheme:light dark;--ink:#173137;--muted:#476066;--paper:#f3f7f6;
--card:#fff;--line:#cbdad7;--accent:#006856}
@media(prefers-color-scheme:dark){:root{--ink:#e1f2ee;--muted:#afc4bf;
--paper:#101d21;--card:#192b2f;--line:#365051;--accent:#79e3c4}}
*{box-sizing:border-box}body{background:var(--paper);color:var(--ink);margin:0;
font:1rem/1.5 system-ui}main{width:min(1080px,92%);margin:5vh auto}
header{font-size:.8rem;color:var(--accent);font-weight:800;letter-spacing:.13em}
h1{font-size:clamp(1.6rem,4vw,2.5rem);margin:.4em 0}h2{margin:0;font-size:1.2rem}
a{color:var(--accent);font-weight:600;text-underline-offset:.25em}
form,dl{display:flex;align-items:end;gap:1rem;flex-wrap:wrap}
select,button{display:block;font:inherit;background:var(--card);color:inherit;
border:1px solid var(--line);border-radius:.5rem;padding:.52em .85em;max-width:100%}
label,dt,p,time{font-size:.9rem;color:var(--muted)}label{max-width:100%}
button{background:var(--accent);color:var(--card);cursor:pointer;font-weight:650}
:focus-visible{outline:3px solid var(--accent);outline-offset:4px}
section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,390px),1fr));gap:1rem}
article,aside{background:var(--card);border:1px solid var(--line);padding:1.4rem;
border-radius:.8rem;overflow-wrap:anywhere}aside,section{margin:1.6rem 0}
dd{font-size:1.5rem;font-weight:650;margin:0;font-variant-numeric:tabular-nums}
code{display:block;margin:.55rem 0}dl{gap:1.4rem}
"""


def render(data):
    names, project, status, detail, rows, total = data

    def field(key, title, options, current):
        return (
            f'<label>{title}<select name="{key}"><option value="">Semua</option>'
            + "".join(
                f"<option{' selected' if item == current else ''}>{escape(item)}</option>"
                for item in options
            )
            + "</select></label>"
        )

    def counters(values):
        return (
            "<dl>"
            + "".join(
                f"<div><dt>{escape(k)}</dt><dd>{v}</dd></div>"
                for k, v in values.items()
            )
            + "</dl>"
        )

    title = "Ringkasan laporan" if detail else "Review lintas repositori"
    body = [
        f'<!doctype html><html lang="id"><meta charset="utf-8"><meta name="viewport" '
        f'content="width=device-width,initial-scale=1"><title>{title} · Repo Guard</title>'
        f"<style>{STYLE}</style><main><header>◈ REPO GUARD</header><h1>{title}</h1>"
    ]
    if detail:
        body.append('<a href="?">← Semua proyek</a>')
    else:
        body.extend(
            [
                '<form method="get">',
                field("project", "Proyek", names, project),
                field("status", "Status", STATES, status),
                '<button>Terapkan</button><a href="?">Atur ulang</a></form>',
            ]
        )
    body.append("<section>")
    for name, revision, synced, counts, key in rows:
        body.append(
            f"<article><h2>{escape(name)}</h2><code>{escape(revision if detail else revision[:12])}</code>"
            f"<time>Sinkronisasi {synced:%d %b %Y · %H:%M:%S} UTC</time>{counters(counts)}"
        )
        if not detail:
            body.append(
                f'<a href="?report={name}&amp;journal={escape(key)}">Lihat laporan {name} →</a>'
            )
        body.append("</article>")
    if not rows:
        body.append(
            "<p>Belum ada laporan yang dapat ditampilkan. Periksa filter, masa berlaku atau izin akses.</p>"
        )
    body.append("</section>")
    if total:
        body.extend(
            [
                "<aside><h2>Penggunaan selama retensi</h2>",
                "<p>Semua review berizin pada proyek yang ditampilkan. Durasi adalah jumlah waktu panel.</p>",
                counters(
                    {
                        "Review": total["reviews"],
                        "Sesi gagal atau batal": total["failures"],
                        "Token tercatat": total["tokens"],
                        "Tanpa data token": total["unknown"],
                        "Detik tercatat": round(total["seconds"], 2),
                        "Panel tanpa durasi": total["unknown_duration"],
                        **{s: total[s] for s in STATES},
                    }
                ),
                "</aside>",
            ]
        )
    return "".join(body) + "</main></html>"


def application(environ, respond):
    """REMOTE_USER ditetapkan oleh server WSGI tepercaya, bukan header HTTP."""
    user = environ.get("REMOTE_USER")
    if not user or environ.get("REQUEST_METHOD") != "GET":
        code, text = "403 Forbidden", "Gunakan akses organisasi yang sah."
    else:
        try:
            data = visible(
                os.environ["REPO_GUARD_DASHBOARD"],
                user,
                environ.get("QUERY_STRING", ""),
            )
            code, text = "200 OK", render(data)
        except (
            KeyError,
            TypeError,
            ValueError,
            OSError,
            sqlite3.Error,
            RecursionError,
        ):
            code, text = (
                "503 Service Unavailable",
                "Dashboard tidak tersedia. Hubungi pengelola.",
            )
    respond(
        code,
        [
            ("Content-Type", "text/html; charset=utf-8"),
            ("Cache-Control", "no-store"),
            ("Referrer-Policy", "no-referrer"),
            ("X-Content-Type-Options", "nosniff"),
            (
                "Content-Security-Policy",
                "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'",
            ),
        ],
    )
    return [text.encode()]
