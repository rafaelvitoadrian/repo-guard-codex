"""Repo Guard console and interactive terminal."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from . import __version__, evidence, operations, proposals, runs
from .broker import PROVIDERS
from .ci import ci
from .inputs import delta
from .integration import LEVELS, gate, isolate
from .metadata import architecture, context, redact
from .panel import batch, display, panel, watch
from .pull import review_pr
from .regression import regress
from .reports import counts, export, location, save, write
from .terminal import fullscreen
from .workspace import interview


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
                print(" ", row["id"], redact(row["rule"]), redact(location(row)))
    print("Tidak muncul lagi tidak berarti sudah diperbaiki.")


def patches(run):
    print(
        "Paket:",
        runs.bundle_status(run),
        "Panel:",
        run.get("patch", {}).get("panel", "—"),
    )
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
        print("".join(c if c.isprintable() or c == "\t" else "?" for c in redact(line)))


def dashboard():
    while True:
        try:
            if sys.stdout.isatty():
                print("\033[2J\033[H\033[1;36m◆ REPO GUARD\033[0m    Laporan lokal\n")
            ids = history()
            choice = input(
                "\n[Nomor] Detail   [n] Baru   [t] Triage   [s] Suggest Patches   [d] Bandingkan   [q] Keluar > "
            ).strip()

            def select(s, ids=ids):
                if not s.isdecimal() or not 1 <= int(s) <= len(ids):
                    raise ValueError("Nomor tidak ada")
                return ids[int(s) - 1]

            if choice == "q":
                return
            if choice == "t":
                path = input("File atau folder laporan > ").strip()
                key = runs.start(evidence.triage_paths([path]), "HEAD", None, "deep")[
                    "id"
                ]
            elif choice == "s":
                key = select(input("Nomor review > "))
                edits = input("Direktori ID.txt (Enter untuk daftar) > ").strip()
                with runs.writer(key):
                    proposals.suggest(argparse.Namespace(run=key, edits=edits))
            elif choice == "n":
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
                        redact(r["rule"]),
                        redact(location(r)),
                        r.get("location_check", ""),
                    )
                cmd = input(
                    "[>] Berikut  [<] Sebelum  [r] Resume  [a] Agen  [p] Patch  [b] Kembali  [q] Keluar > "
                ).strip()
                if cmd == "q":
                    return
                if cmd == "b":
                    break
                if cmd == "a":
                    display(run)
                if cmd == "r":
                    with runs.writer(key):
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
                            with runs.writer(key):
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
    subprocess.SubprocessError,
    RecursionError,
)


def parser():
    p = argparse.ArgumentParser(
        prog="repo-guard",
        description="Review supplied reports. Model calls require --send. PR and hosted commands use GitHub.",
    )
    p.add_argument("--version", action="version", version=f"Repo Guard {__version__}")
    subs = p.add_subparsers(dest="command")
    for name in ("receipt", "restore", "review-pr"):
        command = subs.add_parser(name)
        command.add_argument("target")
        if name == "receipt":
            command.add_argument("code", type=int)
        if name == "restore":
            command.add_argument("digest")
        if name == "review-pr":
            command.add_argument("number", type=int)
            command.add_argument("--publish", action="store_true")
            command.add_argument(
                "--synthetic",
                action="store_true",
                help="Label simulated reviewers in a synthetic test PR",
            )
    subs.add_parser("mcp", help="Local panel server over standard input/output")
    bind = subs.add_parser(
        "link-panel",
        help="Link counts for one local review. Optional anonymous component map.",
    )
    bind.add_argument("run", nargs="?", default="latest")
    org = subs.add_parser("organization", help="Sinkronkan ringkasan ke dashboard privat")
    org.add_argument("config")
    org.add_argument("project")
    action = org.add_mutually_exclusive_group(required=True)
    action.add_argument("--sync", metavar="RUN")
    action.add_argument("--expire", action="store_true")
    action.add_argument("--purge", action="store_true")
    sources = subs.add_parser("deployment-sources", help="Kelola izin sumber deployment Git")
    change = sources.add_mutually_exclusive_group()
    change.add_argument("--approve", metavar="FILE")
    change.add_argument("--revoke", metavar="FILE")
    sources.add_argument("--days", type=int)
    panel_mode = bind.add_mutually_exclusive_group()
    panel_mode.add_argument("--disconnect", action="store_true")
    panel_mode.add_argument(
        "--map",
        action="store_true",
        help="Share component aliases, relations and agent metrics. Print legend locally.",
    )
    controls = subs.add_parser("controls")
    controls.add_argument("inventory")
    controls.add_argument(
        "--evidence",
        action="append",
        default=[],
        help="Compare with explicitly selected JSON declarations",
    )
    controls.add_argument("--strict", action="store_true")
    subs.add_parser("preferences").add_argument("--set", action="append")
    sarif = subs.add_parser("publishable-sarif")
    sarif.add_argument("folder")
    sarif.add_argument("expected")
    sarif.add_argument("output")
    sarif.add_argument("--panel", action="store_true")
    subs.add_parser("start").add_argument("request", nargs="*", metavar="MODE")
    subs.add_parser("usage")
    providers = subs.add_parser("providers")
    providers.add_argument(
        "--last-run",
        metavar="RUN",
        help="Show recorded provider outcomes from an explicit journal without retrying",
    )
    providers.add_argument(
        "--check",
        choices=PROVIDERS,
        help="Check local prerequisites without sending a model request",
    )
    subs.add_parser("new-patch-version").add_argument("run")
    team = subs.add_parser("panel", help="preview or run three independent reviews")
    team.add_argument("run")
    team.add_argument(
        "target", help="finding ID, patch:ID, or patch for the entire set"
    )
    team.add_argument("--evidence")
    bulk = subs.add_parser(
        "batch", help="review pending findings with supplied ID.txt evidence"
    )
    bulk.add_argument("run")
    bulk.add_argument("--evidence-dir")
    bulk.add_argument(
        "--recheck", action="store_true", help="previously verified matches only"
    )
    repeat = subs.add_parser(
        "reverify",
        help="import the current reports and recheck matched and unchanged prior findings",
    )
    repeat.add_argument("revisit", metavar="PRIOR_RUN")
    repeat.add_argument("reports", nargs="+")
    repeat.add_argument("--ref", default="HEAD")
    repeat.add_argument("--evidence-dir")
    repeat.add_argument("--doc", action="append", default=[])
    repeat.add_argument("--scope", action="append", default=[])
    triage = subs.add_parser(
        "triage", help="prioritize supplied reports with optional review panels"
    )
    triage.add_argument("--change-effort", choices=("normal", "thorough"))
    triage.add_argument(
        "--retention", choices=("journal", "results"), default="journal"
    )
    triage.add_argument("--results-dir")
    triage.add_argument(
        "--github-facts", action="append", default=[], metavar="OWNER/REPO@SHA:FILE"
    )
    triage.add_argument("--privacy-output", metavar="NEW_DIR")
    triage.add_argument("--approved-deployment", action="store_true")
    triage.add_argument("--deployment", action="append", default=[])
    triage.add_argument("--connector-export", action="append", default=[])
    triage.add_argument("--tui", action="store_true")
    triage.add_argument("--theme", choices=("auto", "light", "dark"), default="auto")
    for flag in ("ascii", "icons", "reduced-motion"):
        triage.add_argument("--" + flag, action="store_true")
    triage.add_argument("--sealed", action="store_true")
    triage.add_argument("--memory-mib", type=int)
    triage.add_argument(
        "--resolve-fact", action="append", default=[], metavar="KEY=PATH:LINE"
    )
    triage.add_argument("--fresh", action="store_true")
    triage.add_argument("--evidence-dir")
    triage.add_argument("--live", action="store_true")
    triage.set_defaults(recheck=False)
    control = subs.add_parser("control")
    control.add_argument("run")
    control.add_argument("action", choices=("pause", "resume", "cancel"))
    draft = subs.add_parser("draft", help="propose exact edits for verified findings")
    draft.add_argument("run")
    draft.add_argument("--evidence", required=True)
    draft.add_argument("--sealed", action="store_true")
    draft.add_argument("--suggest-tests", action="store_true")
    draft.add_argument("--test-json", help="Trusted test argv as JSON, always isolated")
    draft.add_argument("--verify-patches", action="store_true", default=True)
    draft.add_argument("--revise", action="store_true")
    check = subs.add_parser("check-worktree")
    check.add_argument("run")
    review_ci = subs.add_parser(
        "ci-review", help="require a panel for eligible committed reports"
    )
    review_ci.add_argument("--sealed", action="store_true")
    review_ci.add_argument("--prior-head")
    review_ci.add_argument(
        "--min-confidence", choices=("any", "low", "medium", "high"), default="any"
    )
    review_ci.add_argument("--evidence", required=True)
    review_ci.add_argument("--head", default="HEAD")
    review_ci.add_argument("--base")
    review_ci.add_argument("--reports-dir", default="reports")
    review_ci.add_argument("--output", required=True)
    review_ci.add_argument("--fail-on", choices=LEVELS, default="high")
    review_ci.add_argument("--include-legacy", action="store_true")
    remind = subs.add_parser("remind")
    remind.add_argument("--once", action="store_true")
    remind.add_argument("--event", choices=("push", "pr", "fetch"))
    remind.add_argument("--event-id")
    privacy = subs.add_parser("private-export")
    privacy.add_argument("run")
    privacy.add_argument("--output", required=True)
    for cmd in (team, bulk, repeat, triage, draft, review_ci, privacy):
        cmd.add_argument(
            "--agents", type=int, default=3, help="global simultaneous sessions (1..16)"
        )
        cmd.add_argument(
            "--adaptive", action="store_true", default=cmd in (triage, review_ci)
        )
        cmd.add_argument("--reasoning", choices=("low", "medium", "high"))
        cmd.add_argument("--read", action="append", default=[])
        cmd.add_argument("--rounds", type=int, choices=range(1, 5), default=2)
        cmd.add_argument(
            "--excerpt", action="append", default=[], metavar="FILE:START-END"
        )
        cmd.add_argument("--expand", action="store_true")
        cmd.add_argument("--radius", type=int, default=4)
        cmd.add_argument(
            "--source",
            action="store_true",
            help="include reported source lines from this revision",
        )
        cmd.add_argument(
            "--resume-agents",
            action="store_true",
            help="reuse completed responses for identical requests",
        )
        cmd.add_argument("--send", action="store_true")
        cmd.add_argument("--provider", choices=PROVIDERS, default="codex")
        cmd.add_argument("--model")
        cmd.add_argument(
            "--isolated",
            action="store_true",
            help="isolate API reviewer processes using Linux bubblewrap",
        )
        cmd.add_argument("--timeout", type=int, default=180)
        cmd.add_argument("--budget", type=int, help="run-level token admission budget")
        cmd.add_argument(
            "--max-output",
            type=int,
            default=1024,
            help="per API response, estimate only for Codex",
        )
        cmd.add_argument(
            "--input-rate", type=float, help="USD per million input tokens"
        )
        cmd.add_argument(
            "--output-rate", type=float, help="USD per million output tokens"
        )
    for cmd in (team, bulk, repeat, triage, review_ci):
        cmd.add_argument(
            "--fast",
            action="store_true",
            help="Priority Processing dengan tarif premium",
        )
        cmd.add_argument(
            "--fallback",
            action="append",
            metavar="PENYEDIA:MODEL",
            default=[],
            help="Izinkan satu model cadangan per opsi, maksimal dua pada penyedia yang sama",
        )
        cmd.add_argument(
            "--budget-usd",
            type=float,
            help="Batas penerimaan USD berdasarkan tarif maksimum",
        )
    reg = subs.add_parser(
        "regress", help="execute trusted tests in disposable checkouts"
    )
    reg.add_argument("--timeout", type=int, default=300)
    reg.add_argument("--trace-python", action="store_true")
    reg.add_argument("--each", action="store_true")
    reg.add_argument("--isolated", action="store_true")
    reg.add_argument("--contract", action="append", default=[])
    reg.add_argument("--behavior", action="store_true")
    reg.add_argument("run")
    reg.add_argument("argv", nargs=argparse.REMAINDER)
    for name in ("interview", "discover"):
        survey = subs.add_parser(name)
        survey.add_argument("--ref", default="HEAD")
        if name == "interview":
            survey.add_argument(
                "--save",
                action="store_true",
                help="persist model and replace current notes",
            )
    policy = subs.add_parser(
        "gate", help="check local review confidence and effective severity"
    )
    policy.add_argument("run")
    live = subs.add_parser("live", help="follow stages and review activity")
    live.add_argument("run", nargs="?", default="latest")
    live.add_argument("--once", action="store_true")
    ctx = subs.add_parser("context", help="store or show this project's declared facts")
    ctx.add_argument("--set", metavar="FILE")
    ctx.add_argument("--clear", action="store_true")
    view = subs.add_parser("map", help="generate expandable project map")
    view.add_argument("run", nargs="?", default="latest")
    dash = subs.add_parser("dashboard", help="live terminal dashboard")
    dash.add_argument("run", nargs="?", default="latest")
    dash.add_argument("--ascii", action="store_true")
    dash.add_argument("--icons", action="store_true")
    dash.add_argument("--theme", choices=("auto", "light", "dark"), default="auto")
    dash.add_argument("--reduced-motion", action="store_true")
    dash.add_argument(
        "--follow",
        action="store_true",
        help="Wait for the first review and follow the latest local journal",
    )
    dash.add_argument("--menu", action="store_true", help="open classic review menu")
    subs.add_parser("history", help="list local runs")
    new = subs.add_parser("review", help="import existing SARIF/JSON reports")

    for item in (new, triage):
        item.add_argument("reports", nargs="+")
        item.add_argument("--ref", default="HEAD")
        item.add_argument("--base")
        item.add_argument("--pause-after", choices=("file", "import", "locations"))
        item.add_argument("--choose", action="store_true")
        item.add_argument("--doc", action="append", default=[])
        item.add_argument("--scope", action="append", default=[])
        item.add_argument("--revisit", metavar="PRIOR_RUN")
    prop = subs.add_parser(
        "suggest-patches",
        help="prepare a checked series from reviewed ID.txt replacements",
    )
    prop.add_argument("run")
    prop.add_argument("--edits")
    for item in (draft, prop):
        item.add_argument("--select", default="all")
        item.add_argument("--allow-file", action="append", default=[])
    suggest = subs.add_parser(
        "suggest-pr", help="preview accepted changes for a pull request"
    )
    suggest.add_argument("run")
    suggest.add_argument("number", type=int)
    suggest.add_argument("--panel-approved", action="store_true")
    suggest.add_argument("--publish", action="store_true")
    suggest.add_argument(
        "--synthetic",
        action="store_true",
        help="Label simulated reviewers in a synthetic test PR",
    )
    sub = subs.add_parser("doctor", help="check prerequisites")
    sub.add_argument("--sandbox", action="store_true")
    sub = subs.add_parser(
        "install-cli", help="install a managed launcher from the plugin"
    )
    sub.add_argument("--bin-dir", default="~/.local/bin")
    sub = subs.add_parser("session", help="emit compact dashboard events for Codex")
    sub.add_argument("run", nargs="?", default="latest")
    sub.add_argument("--follow", action="store_true")
    sub.add_argument("--seconds", type=int, default=15)
    sub = subs.add_parser("hosted", help="read GitHub Code Scanning alerts via gh")
    mode = sub.add_mutually_exclusive_group()
    mode.add_argument("--status", action="store_true")
    mode.add_argument(
        "--sarif",
        metavar="FILE",
        help="Read a local SARIF export without contacting GitHub",
    )
    mode.add_argument("--alert", type=int)
    mode.add_argument("--onboard", action="store_true")
    sub.add_argument("--latest-commit")
    sub.add_argument("--import-report", action="store_true")
    auto = subs.add_parser(
        "ci", help="validate committed reports, optionally compare two Git trees"
    )
    auto.add_argument("--head", default="HEAD")
    auto.add_argument("--base")
    pr = subs.add_parser("pr", help="read GitHub PR report data via gh and git fetch")
    pr.add_argument("number", type=int)
    pr.add_argument(
        "--history-author",
        help="Opt into read-only prior review reconciliation for one trusted GitHub login",
    )
    pr.add_argument(
        "--checks", type=int, default=1, help="number of checks at 60-second intervals"
    )
    pr.add_argument("--output", default=".repo-guard")
    pr.add_argument("--inline", action="store_true", help="prepare inline.json locally")
    pr.add_argument(
        "--publish", action="store_true", help="post the inline comments to this PR"
    )
    auto.add_argument(
        "--isolated",
        action="store_true",
        help="Linux bubblewrap, fresh output directory required",
    )
    for command in (pr, auto, policy):
        command.add_argument(
            "--min-confidence", choices=("any", "low", "medium", "high"), default="any"
        )
        command.add_argument(
            "--fail-on", choices=LEVELS, default="high" if command is policy else "off"
        )
    for command in (pr, auto):
        command.add_argument("--include-legacy", action="store_true")
        command.add_argument("--reports-dir", default="reports")
        command.add_argument("--require-reports", action="store_true")
        command.add_argument(
            "--strict", action="store_true", help="fail on unconfirmed locations"
        )
    auto.add_argument("--output", default=".repo-guard/ci")
    auto.add_argument("--prior-head")
    for arg in (new, triage, auto, pr):
        arg.add_argument(
            "--effort",
            choices=EFFORTS + (("auto",) if arg in (new, triage) else ()),
            default="deep" if arg != new else "standard",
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
            arg.add_argument("--reason")
            arg.add_argument("--ids", nargs="+", help="verified IDs in patch order")
    return p


def main():
    p = parser()
    args = p.parse_args()
    cmd = args.command
    try:
        if (
            cmd
            in (
                "draft",
                "regress",
                "panel",
                "batch",
                "decide",
                "patches",
                "suggest-patches",
                "suggest-pr",
                "review-pr",
                "map",
                "resume",
                "gate",
            )
            and getattr(args, "run", None)
            and runs.read(args.run, False).get("mode") == "standalone"
        ):
            raise ValueError("Requires a Git-backed review")
        if cmd in (
            "panel",
            "batch",
            "regress",
            "decide",
            "resume",
            "patches",
            "suggest-patches",
            "suggest-pr",
            "draft",
        ):
            with runs.writer(args.run) as key:
                args.run = key
                return dispatch(p, args)
        return dispatch(p, args)
    except (KeyboardInterrupt, EOFError):
        return 130
    except ERRORS as exc:
        print("Repo Guard:", redact(str(exc)), file=sys.stderr)
        return 2


def dispatch(p, args):
    cmd = args.command
    from . import lifecycle

    isolated = getattr(args, "isolated", False)
    sealed = getattr(args, "sealed", False)
    if isolated or sealed:
        if getattr(args, "provider", None) == "codex" and (
            isolated or getattr(args, "send", False)
        ):
            raise ValueError(
                "Codex CLI tidak mendukung --isolated atau pengiriman --sealed. "
                "Gunakan penyedia API yang disetujui di Linux."
            )
        from .sandbox import require_linux

        require_linux()
    if cmd in ("link-panel", "mcp"):
        from . import bridge

        return bridge.serve() if cmd == "mcp" else bridge.link(args)
    if cmd == "organization":
        from .organization import command
        return command(args)
    if cmd == "deployment-sources":
        from .sources import manage
        if not lifecycle.inside():
            raise ValueError("Gunakan dalam repositori Git")
        return manage(args)
    if cmd == "controls":
        from .declarations import compare

        return compare(args.inventory, args.evidence, args.strict)
    if cmd == "preferences":
        return lifecycle.preferences(args)
    if cmd == "remind" and not lifecycle.preferences(args):
        return 0
    if not getattr(args, "sealed_child", False) and (
        cmd == "dashboard"
        or (cmd == "triage" and args.tui)
        or getattr(args, "send", False)
    ):
        lifecycle.preferences(args)
    if (
        getattr(args, "fast", False)
        or getattr(args, "fallback", None)
        or getattr(args, "budget_usd", None) is not None
    ):
        from .broker import configure

        configure(args)
        if getattr(args, "privacy_output", None):
            raise ValueError(
                "Jalankan private-export secara terpisah dari panel dengan kebijakan biaya"
            )
    if cmd == "publishable-sarif":
        from .delivery import checked_sarif

        return checked_sarif(args)
    if cmd in ("usage", "start", "providers", "new-patch-version"):
        return lifecycle.launcher(args)
    if cmd == "triage":
        if args.change_effort and not args.base:
            raise ValueError("Change effort requires --base")
        if args.change_effort == "thorough":
            args.expand = True
            args.effort = "deep"
            args.radius = max(12, args.radius)
        if args.approved_deployment and (
            args.sealed or args.memory_mib is not None or args.retention != "journal"
            or args.github_facts or args.connector_export or args.deployment or not lifecycle.inside()
        ):
            raise ValueError("Gunakan hanya sumber yang disetujui di jurnal Git lokal")
        if args.github_facts and args.sealed:
            raise ValueError("Connector reads are not supported in sealed mode")
        if args.privacy_output:
            if (
                not args.send
                or args.sealed
                or args.retention == "results"
                or args.pause_after
                or not args.source
                or Path(args.privacy_output).exists()
            ):
                raise ValueError(
                    "Use --privacy-output with --source --send on a journal run and choose a new directory"
                )
            from .delivery import privacy

            current = lifecycle.vars_copy(args, privacy_output=None)
            code = dispatch(p, current)
            if code:
                return code
            if not getattr(current, "run", None):
                raise ValueError("No review for privacy export")
            return privacy(lifecycle.vars_copy(current, output=args.privacy_output))
        if args.retention == "results":
            return lifecycle.transient(args, p)
        if not lifecycle.inside():
            show(lifecycle.standalone(args, evidence.triage_paths(args.reports)))
            return 0
    if cmd == "draft" and args.suggest_tests:
        if args.send:
            raise ValueError("Preview test options without --send")
        return lifecycle.test_plan(runs.read(args.run))
    if cmd in ("remind", "private-export"):
        from . import delivery

        if cmd == "remind":
            return delivery.reminders(args.once, args.event, args.event_id)
        return delivery.privacy(args)
    if cmd in ("receipt", "restore", "review-pr"):
        from . import delivery

        if cmd == "receipt":
            return delivery.receipt(args.target, args.code)
        if cmd == "restore":
            show(delivery.restore(args.target, args.digest))
            return 0
        return delivery.reviewed_comments(
            args.target, args.number, args.publish, args.synthetic
        )
    if cmd in ("ci-review", "draft") and args.sealed:
        from .sealed import launch

        return launch(args)
    if not cmd and not sys.stdin.isatty():
        p.print_help()
    elif cmd in (None, "dashboard"):
        follow = getattr(args, "follow", False)
        if follow and (
            args.menu
            or args.run != "latest"
            or not sys.stdout.isatty()
            or not sys.stdin.isatty()
        ):
            raise ValueError(
                "Use dashboard --follow with a terminal, without --menu or a fixed run ID"
            )
        if (
            sys.stdout.isatty()
            and sys.stdin.isatty()
            and not getattr(args, "menu", False)
            and (follow or runs.entries())
        ):
            fullscreen(getattr(args, "run", "latest"), args)
        else:
            dashboard()
    elif cmd == "gate":
        run = runs.read(args.run)
        from .quality import assess

        assess(run)
        blocked = gate(run, args.fail_on, args.min_confidence, source=False)
        print(json.dumps(run["policy"]))
        return 3 if blocked else 0
    elif cmd == "regress":
        args.behavior = args.behavior or bool(args.contract)
        return regress(args)
    elif cmd == "batch":
        return batch(args)
    elif cmd in ("interview", "discover"):
        interview(args)
    elif cmd == "panel":
        return panel(args)
    elif cmd == "live":
        watch(args.run, args.once)
    elif cmd == "context":
        dest = runs.root() / "context.json"
        if args.clear and args.set:
            raise ValueError("Choose --set or --clear")
        if args.clear:
            dest.unlink(missing_ok=True)
        elif args.set:
            dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            save(dest, context(args.set))
        print(json.dumps(context(dest) if dest.exists() else {}, indent=2))
    elif cmd == "map":
        run = runs.read(args.run)
        target = runs.folder(run["id"]) / "map.html"
        write(
            target,
            '<!doctype html><html lang="id"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Repo Guard</title><style>body{font:16px system-ui;max-width:960px;margin:4vw auto;padding:12px;color:#143749;background:#f3f8f8;overflow-wrap:anywhere}details{background:white;margin:6px;padding:12px;border-left:4px solid teal}summary{cursor:pointer}li{margin:6px}</style><main>REPO GUARD · '
            + run["rev"][:12]
            + architecture(run)
            + "</main></html>",
        )
        print(target)
    elif cmd == "pr":
        return review_pr(args)
    elif cmd == "ci-review":
        from .pipeline import verify

        return verify(args)
    elif cmd == "ci":
        return isolate(args) if args.isolated else ci(args)
    elif cmd == "reverify":
        if not args.source and not args.evidence_dir:
            raise ValueError("Supply --source or --evidence-dir")
        current = runs.start(
            evidence.triage_paths(args.reports), args.ref, None, "deep", options=args
        )
        show(current)
        if not any(r.get("recheck", {}).get("pending") for r in current["rows"]):
            print("No matching prior findings to recheck")
            return 0
        args.recheck = True
        with runs.writer(current["id"]) as key:
            args.run = key
            return batch(args)
    elif cmd == "triage" and (args.sealed or args.memory_mib is not None):
        from .sealed import launch

        return launch(args)
    elif cmd in ("review", "triage"):
        paths = evidence.triage_paths(args.reports) if cmd == "triage" else args.reports
        current = runs.start(
            paths, args.ref, args.base, args.effort, args.pause_after, args
        )
        show(current)
        if (
            cmd == "triage"
            and current["stage"] == "complete"
            and (args.send or args.source or args.evidence_dir)
        ):
            if not current["rows"]:
                return 0
            with runs.writer(current["id"]) as key:
                args.run = key
                if (
                    args.tui
                    and args.send
                    and sys.stdin.isatty()
                    and sys.stdout.isatty()
                ):
                    from concurrent.futures import ThreadPoolExecutor

                    with ThreadPoolExecutor(max_workers=1) as executor:
                        job = executor.submit(batch, args)
                        try:
                            fullscreen(key, args)
                        finally:
                            if (runs.folder(key) / "control").exists() and (
                                runs.folder(key) / "control"
                            ).read_text() == "pause":
                                write(runs.folder(key) / "control", "cancel")
                        return job.result()
                args.tui = False
                return batch(args)
    elif cmd == "control":
        write(runs.folder(args.run) / "control", args.action)
    elif cmd == "check-worktree":
        from .drafts import check_worktree

        return check_worktree(args.run)
    elif cmd == "draft":
        if args.revise and not args.verify_patches:
            raise ValueError("Use --revise with --verify-patches")
        from .drafts import build

        return build(args)
    elif cmd == "suggest-patches":
        return proposals.suggest(args)
    elif cmd == "suggest-pr":
        return proposals.suggest_pr(args)
    elif cmd == "doctor":
        return operations.doctor(args)
    elif cmd == "install-cli":
        return operations.install(args)
    elif cmd == "session":
        return operations.session(args)
    elif cmd == "hosted":
        return operations.hosted(args)
    elif cmd == "resume":
        write(runs.folder(args.run) / "control", "resume")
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
                redact(r["rule"]),
                redact(location(r)),
                r.get("location_check", ""),
                r.get("rigor", "—"),
                r.get("confidence", "—"),
                r.get("assessed_severity", "—"),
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
            run = runs.mark(args.run, args.mark, args.reason)
        else:
            run = runs.read(args.run)
        patches(run)
        if args.show:
            preview(run)
    return 0
