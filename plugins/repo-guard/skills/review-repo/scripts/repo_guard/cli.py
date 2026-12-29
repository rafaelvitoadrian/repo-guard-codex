"""Repo Guard console and interactive terminal."""

import argparse
import subprocess
import sys
from pathlib import Path

from . import runs
from .ci import ci
from .inputs import delta
from .pull import review_pr
from .reports import counts, export, location


def history():
    items = []
    print("REPO GUARD   /   Riwayat review")
    for index, path in enumerate(runs.entries(), 1):
        row = runs.read(path.parent.name, False)
        items.append(row["id"])
        print(
            f"{index:>3}   {row['id']}   {row['rev'][:8]}   {row['effort']:<8} {row['stage']:<10} {len(row['rows']):>4} entri"
        )
    if not items:
        print("Belum ada review.")
    return items


def show(run):
    print(f"\n{run['id']}   {run['rev'][:12]}  /  {run['stage']}  /  {run['effort']}")
    print(f"Impor {run['processed']}/{len(run['inputs'])}")
    if run["stage"] == "complete":
        print("   ".join(f"{k}: {v}" for k, v in counts(run)))
        print("Laporan:", runs.folder(run["id"]) / "report")
        print("Patch:", runs.bundle_status(run))
    else:
        print("Lanjutkan dengan repo-guard resume", run["id"])


def changes(a, b):
    x, y = runs.read(a), runs.read(b)
    if x["effort"] != y["effort"] or x["base"] != y["base"]:
        print("Cakupan atau kedalaman berbeda.")
    diff = delta(x["rows"], y["rows"])
    for label, ids in diff.items():
        print(f"{label}: {len(ids)}")
        ids = set(ids)
        for row in (x if label == "absent" else y)["rows"]:
            if row["id"] in ids:
                print(" ", row["id"], row["rule"], location(row))
    print("Tidak muncul lagi tidak berarti sudah diperbaiki.")


def patches(run):
    print("Paket:", runs.bundle_status(run))
    if run.get("patch"):
        p = run["patch"]
        print(runs.folder(run["id"]) / "patches")
        for name, fid in zip(
            sorted(n for n in p["files"] if n.startswith("SEC-")), p["order"]
        ):
            print(name, fid, p["files"][name][:12])
        print("ALL_SECURITY_FIXES.patch", p["files"]["ALL_SECURITY_FIXES.patch"])


def preview(run):
    if runs.bundle_status(run) in {"none", "stale"}:
        raise ValueError("No valid patch set")
    path = runs.folder(run["id"]) / "patches" / "ALL_SECURITY_FIXES.patch"
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        print("".join(c if c.isprintable() or c == "\t" else "?" for c in line))


def dashboard():
    while True:
        try:
            if sys.stdout.isatty():
                print("\033[2J\033[H\033[1;36m◆ REPO GUARD\033[0m    Laporan lokal\n")
            ids = history()
            choice = input(
                "\n[Nomor] Detail   [n] Baru   [d] Bandingkan   [q] Keluar > "
            ).strip()

            def select(s, ids=ids):
                if not s.isdecimal() or not 1 <= int(s) <= len(ids):
                    raise ValueError("Nomor tidak ada")
                return ids[int(s) - 1]

            if choice == "q":
                return
            if choice == "n":
                path = input("File SARIF / JSON > ").strip()
                effort = (
                    input("quick / standard / deep [standard] > ").strip() or "standard"
                )
                if effort not in EFFORTS:
                    raise ValueError("Mode tidak dikenal")
                key = runs.start([path], "HEAD", None, effort)["id"]
            elif choice == "d":
                changes(select(input("Nomor awal > ")), select(input("Nomor akhir > ")))
                input("Enter untuk kembali ")
                continue
            else:
                key = select(choice)
            page = 0
            while True:
                run = runs.read(key, False)
                show(run)
                for r in run["rows"][page : page + 10]:
                    print(
                        r["id"],
                        r["status"],
                        r["rule"],
                        location(r),
                        r.get("location_check", ""),
                    )
                cmd = input(
                    "[>] Berikut  [<] Sebelum  [r] Resume  [p] Patch  [b] Kembali  [q] Keluar > "
                ).strip()
                if cmd == "q":
                    return
                if cmd == "b":
                    break
                if cmd == "r":
                    runs.resume(key)
                if cmd == ">" and page + 10 < len(run["rows"]):
                    page += 10
                if cmd == "<":
                    page = max(0, page - 10)
                if cmd == "p":
                    patches(run)
                    if run.get("patch"):
                        status = input(
                            "[v] Lihat diff  accepted / rejected / pending atau Enter > "
                        ).strip()
                        if status == "v":
                            preview(run)
                        if status in CHOICES:
                            runs.mark(key, status)
        except ERRORS as exc:
            print("Error:", exc)
            input("Enter untuk kembali ")


EFFORTS = ("quick", "standard", "deep")
CHOICES = ("accepted", "rejected", "pending")
ERRORS = (
    ValueError,
    KeyError,
    OSError,
    TypeError,
    AttributeError,
    subprocess.CalledProcessError,
    RecursionError,
)


def parser():
    p = argparse.ArgumentParser(
        prog="repo-guard",
        description="Review existing reports offline. Run without arguments for interactive mode.",
    )
    p.add_argument("--version", action="version", version="Repo Guard 2.0.1")
    subs = p.add_subparsers(dest="command")
    subs.add_parser("dashboard", help="interactive history and patch dashboard")
    subs.add_parser("history", help="list local runs")
    new = subs.add_parser("review", help="import existing SARIF/JSON reports")
    new.add_argument("reports", nargs="+")
    new.add_argument("--ref", default="HEAD")
    new.add_argument("--base", help="mark files changed since this commit")
    new.add_argument("--pause-after", choices=("file", "import", "locations"))
    auto = subs.add_parser(
        "ci", help="validate committed reports, optionally compare two Git trees"
    )
    auto.add_argument("--head", default="HEAD")
    auto.add_argument("--base")
    pr = subs.add_parser("pr", help="read GitHub PR report data via gh and git fetch")
    pr.add_argument("number", type=int)
    pr.add_argument(
        "--checks", type=int, default=1, help="number of checks at 60-second intervals"
    )
    pr.add_argument("--output", default=".repo-guard")
    for command in (pr, auto):
        command.add_argument("--reports-dir", default="reports")
        command.add_argument("--require-reports", action="store_true")
        command.add_argument(
            "--strict", action="store_true", help="fail on unconfirmed locations"
        )
    auto.add_argument("--output", default=".repo-guard/ci")
    for arg in (new, auto, pr):
        arg.add_argument(
            "--effort", choices=EFFORTS, default="deep" if arg != new else "standard"
        )
    diff = subs.add_parser("compare", help="compare runs by rule, path and line")
    diff.add_argument("before")
    diff.add_argument("after")
    for name, desc in [
        ("resume", "continue from checkpoint"),
        ("show", "show results and IDs"),
        ("export", "copy HTML, JSON and Markdown reports"),
        ("decide", "import two reviews per finding"),
        ("patches", "list, validate or record a decision on a patch bundle"),
    ]:
        arg = subs.add_parser(name, help=desc)
        arg.add_argument("run", help="run ID or latest")
        if name == "export":
            arg.add_argument("directory")
        if name == "decide":
            arg.add_argument("file")
        if name == "patches":
            g = arg.add_mutually_exclusive_group()
            g.add_argument(
                "--show", action="store_true", help="print the validated combined diff"
            )
            g.add_argument("--check", metavar="DIRECTORY")
            g.add_argument("--mark", choices=CHOICES)
            arg.add_argument("--ids", nargs="+", help="verified IDs in patch order")
    return p


def main():
    p = parser()
    args = p.parse_args()
    cmd = args.command
    try:
        if not cmd and not sys.stdin.isatty():
            p.print_help()
        elif cmd in (None, "dashboard"):
            dashboard()
        elif cmd == "pr":
            return review_pr(args)
        elif cmd == "ci":
            return ci(args)
        elif cmd == "review":
            show(
                runs.start(
                    args.reports, args.ref, args.base, args.effort, args.pause_after
                )
            )
        elif cmd == "resume":
            show(runs.resume(args.run))
        elif cmd == "history":
            history()
        elif cmd == "show":
            run = runs.read(args.run, False)
            show(run)
            for r in run["rows"]:
                print(
                    r["id"],
                    r["status"],
                    r["rule"],
                    location(r),
                    r.get("location_check", ""),
                )
        elif cmd == "compare":
            changes(args.before, args.after)
        elif cmd == "decide":
            show(runs.decide(args.run, args.file))
        elif cmd == "export":
            run = runs.read(args.run)
            target = Path(args.directory)
            if runs.bundle_status(run) == "stale":
                raise ValueError("Patch files changed")
            target.mkdir(mode=0o700, parents=True, exist_ok=False)
            export(target, runs.public(run))
            print(target.resolve())
        elif cmd == "patches":
            if bool(args.ids) != bool(args.check):
                p.error("--ids and --check must be used together")
            if args.check:
                run = runs.attach(args.run, args.check, args.ids)
            elif args.mark:
                run = runs.mark(args.run, args.mark)
            else:
                run = runs.read(args.run)
            patches(run)
            if args.show:
                preview(run)
        return 0
    except (KeyboardInterrupt, EOFError):
        return 130
    except ERRORS as exc:
        print("Repo Guard:", exc, file=sys.stderr)
        return 2
