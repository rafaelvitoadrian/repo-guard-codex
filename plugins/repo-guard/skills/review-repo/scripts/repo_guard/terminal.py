"""Keyboard-driven dashboard. Render journal snapshots without running project code."""

import os
import time
from collections import Counter

from . import runs
from .inputs import tree
from .metadata import redact
from .outcomes import effective
from .reports import location


def content(run, page, paths, selected=None):
    rows = run["rows"]
    panels = run.get("panels", [])
    patch = run.get("patch", {})
    if page == "Findings":
        return [
            f"{r['id']}  {effective(r):<8} {r['status']:<12} {r.get('rigor', 0):3}  {r.get('confidence', '-'):<7} {r['rule']} · {location(r)}"
            for r in rows
        ]
    if page == "Map":
        counts = Counter(r["path"] for r in rows)
        marks = {}
        for row in rows:
            marks.setdefault(row["path"], []).append(
                effective(row) if "severity" in row else "unknown"
            )
        for task in panels:
            for name, span in task.get("ranges", {}).items():
                marks.setdefault(name, []).append(
                    f"L{span[0]}-{span[1]} "
                    + ",".join(
                        v["actor"]
                        for v in task["votes"]
                        if v["state"] not in ("queued", "done", "failed", "cancelled")
                    )
                )
        if selected is not None:
            return [
                f"{counts[p]:4}  {p}  "
                + " ".join(marks.get(p, []))
                + " "
                + ("#" * run.get("tiles", {}).get(p, 0).bit_length())
                for p in paths[selected]
            ]
        lines = []
        for name, deps in run.get("context", {}).get("components", {}).items():
            lines.append("  " + name + " → " + (", ".join(deps) or "—"))
        active = {}
        for panel in panels:
            name = panel.get("component")
            if name:
                active[name] = (
                    [
                        v["actor"]
                        for v in panel["votes"]
                        if v.get("state")
                        not in ("done", "failed", "queued", "cancelled")
                    ]
                    if panel["result"] == "running"
                    else []
                )
        largest = max((len(group) for group in paths.values()), default=1)
        return [
            f"{d:<23} {(' • ' + ', '.join(active[d])) if active.get(d) else ''} {'█' * max(1, int(16 * len(group) / largest)):<16} {len(group):5} files   {sum(counts[p] for p in group):4} findings"
            for d, group in paths.items()
        ] + lines
    if page == "Votes":
        lines = []
        for p in reversed(panels):
            lines.append(
                f"{p['target']} · {p.get('provider', 'codex')} · {p['result']} · estimasi USD {p.get('estimated_usd', '?')} · aktual USD {p['actual_usd'] if p.get('actual_usd') is not None else '?'}"
            )
            for v in p["votes"]:
                u = v.get("usage") or {}
                lines.append(
                    f"  {v['actor']:<22} {v['state']:<12} {v.get('verdict', '—'):<13} {v.get('severity', '—')} in {u.get('input_tokens', '?')} out {u.get('output_tokens', '?')}"
                )
                if v.get("evidence"):
                    lines.append("    " + v["evidence"])
        return lines
    if page == "Activity":
        lines = []
        for p in panels:
            lines.append((p["started"], p["target"], "start"))
            lines.extend(p.get("timeline", []))
            if p.get("finished"):
                lines.append((p["finished"], p["target"], p["result"]))
        return [
            time.strftime("%H:%M:%S", time.localtime(t)) + f"  {role:<24} {state}"
            for t, role, state in reversed(lines)
        ]
    if page == "Patches":
        from .artifacts import patch_state

        return (
            [
                f"{patch.get('decision', 'pending')} · panel {patch.get('panel', 'pending')}"
            ]
            + [f"{r['id']} · {patch_state(run, r)}" for r in rows]
            + [f"{name:<28} {sha[:16]}" for name, sha in patch.get("files", {}).items()]
            + [
                f"test {t['command'][:12]} · before {t['before']} → after {t['after']}"
                for t in patch.get("regressions", [])
            ]
        )
    return []


def fullscreen(key, options=None):
    try:
        import curses
    except ImportError as exc:
        raise ValueError("Use dashboard --menu on terminals without curses") from exc
    pages = ["Findings", "Map", "Votes", "Activity", "Patches"]

    def loop(screen):
        try:
            curses.curs_set(0)
        except curses.error:
            pass
        import textwrap

        from .reports import write

        ascii_mode = getattr(options, "ascii", False) or os.getenv("LC_ALL") in (
            "C",
            "POSIX",
        )
        icons = getattr(options, "icons", False) and not ascii_mode
        reduced = (
            getattr(options, "reduced_motion", False)
            or bool(os.getenv("REPO_GUARD_SLOW_LINK"))
            or 0 < curses.baudrate() < 19200
        )
        theme = getattr(options, "theme", "auto")
        if theme == "auto" and os.getenv("REPO_GUARD_THEME") in ("light", "dark"):
            theme = os.getenv("REPO_GUARD_THEME")
        if theme == "auto" and os.getenv("COLORFGBG"):
            bg = os.environ["COLORFGBG"].split(";")[-1]
            if bg.isdigit():
                theme = "light" if int(bg) in (7, 15) else "dark"
        if theme != "auto" and "NO_COLOR" not in os.environ and curses.has_colors():
            curses.start_color()
            colors = (curses.COLOR_BLACK, curses.COLOR_WHITE)
            curses.init_pair(1, *(colors if theme == "light" else colors[::-1]))
            screen.bkgd(" ", curses.color_pair(1))
        screen.timeout(1800 if reduced else 350)
        detail = help_open = False
        index = pos = 0
        revision = selected = None
        paths = {}
        hidden = False
        previous = None
        while True:
            follow = getattr(options, "follow", False)
            if hidden or (follow and not runs.entries()):
                screen.erase()
                height, width = screen.getmaxyx()
                label = (
                    "Panel hidden | Ctrl+G restore | q quit"
                    if hidden
                    else "Waiting for a local review | Ctrl+G hide | q quit"
                )
                if height and width > 1:
                    screen.addnstr(0, 0, label, width - 1)
                screen.refresh()
                ch = screen.getch()
                if ch in (ord("q"), ord("Q")):
                    break
                if ch == 7:
                    hidden = not hidden
                continue
            try:
                run = runs.read(key, False)
            except FileNotFoundError:
                if not follow:
                    raise
                time.sleep(0.25)
                continue
            if run["id"] != previous:
                pos = 0
                detail = help_open = False
                selected = revision = None
                paths = {}
                previous = run["id"]
            if index == 1 and run["rev"] != revision and run["rev"] != "unavailable":
                paths = {}
                revision = run["rev"]
                selected = None
                for path in sorted(tree(revision)):
                    group = path.split("/")[0] if "/" in path else "/"
                    paths.setdefault(group, []).append(path)
            height, width = screen.getmaxyx()
            screen.erase()
            stages = ["Import", "Evidence", "Votes", "Report", "Patches"]
            stage = (
                4
                if run.get("patch")
                else 0
                if run["stage"] != "complete"
                else 2
                if any(p["result"] == "running" for p in run.get("panels", []))
                else 3
                if run.get("panels")
                else 1
            )

            def put(y, message, style=0, width=width, height=height):
                if 0 <= y < height and width > 1:
                    safe = "".join(
                        c if c.isprintable() else "?" for c in redact(message)
                    )
                    if ascii_mode:
                        safe = (
                            safe.replace("█", "#")
                            .replace("›", ">")
                            .replace("→", ">")
                            .replace("←", "<")
                            .encode("ascii", "replace")
                            .decode()
                        )
                    try:
                        screen.addnstr(y, 0, safe, width - 1, style)
                    except curses.error:
                        pass

            c = run.get("coverage", {})
            panels = run.get("panels", [])
            usage = [v.get("usage") or {} for p in panels for v in p["votes"]]
            tokens = sum(
                u.get("input_tokens", 0) + u.get("output_tokens", 0) for u in usage
            )
            partial = "+" if any(not u for u in usage) else ""
            if width < 75 or height < 10:
                p = run.get("progress", {})
                prices = [p.get("estimated_usd") for p in panels]
                amount = sum(x for x in prices if x is not None)
                price = (
                    f"{amount:.4f}" + ("+" if None in prices else "")
                    if any(x is not None for x in prices)
                    else "?"
                )
                put(
                    0,
                    " REPO GUARD · " + stages[stage] + " · " + pages[index],
                    curses.A_BOLD,
                )
                put(
                    1,
                    f" {p.get('completed', 0)}/{p.get('total', 0)} · {tokens}{partial} tokens · est. USD {price} · {p.get('stage', run['stage'])}",
                )
                items = content(run, pages[index], paths, selected) or ["—"]
                pos = min(max(pos, 0), len(items) - 1)
                for n, line in enumerate(
                    textwrap.wrap(items[pos], width=max(5, width - 2))[
                        : max(0, height - 3)
                    ]
                ):
                    put(2 + n, " " + line)
                put(height - 1, " Tab · j/k · Ctrl+G · q", curses.A_REVERSE)
                screen.refresh()
                ch = screen.getch()
                if ch in (ord("q"), ord("Q")):
                    break
                if ch == 7:
                    hidden = True
                    continue
                if ch in (9, curses.KEY_RIGHT, ord("l")):
                    index, pos, selected = (index + 1) % len(pages), 0, None
                if ch in (ord("j"), curses.KEY_DOWN):
                    pos += 1
                if ch in (ord("k"), curses.KEY_UP):
                    pos -= 1
                continue
            budget = panels[-1].get("budget") if panels else None
            put(
                0,
                f" REPO GUARD    {run['rev'][:10]}   {run['stage']}  {run['processed']}/{len(run['inputs'])} reports    {tokens}{partial} tokens / {budget or '—'}",
                curses.A_BOLD,
            )
            put(
                1,
                f" Locations {c.get('located', 0)}/{len(run['rows'])}    Reviewed {c.get('reviewed', 0)}    Decisions {c.get('decided', 0)}    {run['id']}",
            )
            put(
                3,
                "    ".join(f"[{p}]" if n == index else p for n, p in enumerate(pages)),
                curses.A_REVERSE,
            )
            put(
                4,
                (" \uf00c " if icons else " ")
                + " > ".join(
                    "[" + s + "]" if n == stage else s for n, s in enumerate(stages)
                ),
            )
            lines = content(run, pages[index], paths, selected) or ["—"]
            pos = max(0, min(pos, len(lines) - 1))
            g = run.get("progress", {})
            put(
                2,
                f" {g.get('stage', 'import')}  {g.get('completed', 0)}/{g.get('total', 0)} sessions  {g.get('files', 0)} files  {g.get('lines', 0)} selected lines   ? Help",
            )
            description = [lines[pos]]
            if index == 0 and run["rows"]:
                r = run["rows"][pos]
                description += [
                    f"Deployment {r.get('deployment', 'unknown')}",
                    f"Confidence {r.get('confidence', 'unknown')}",
                ] + [
                    f"{v['actor']} · {v.get('evidence', 'pending')}"
                    for v in r.get("reviews", [])
                ]
            if help_open:
                description = [
                    "SHORTCUTS",
                    "Tab / h l   pages",
                    "j k   select",
                    "Enter   inspect",
                    "Esc   back",
                    "p pause · r resume · x cancel queued work",
                    "Bars = file count, # = size, active = assigned context",
                    "Ctrl+G hide or restore · q quit",
                ]
            side = width >= 110 and not detail
            split = int(width * 0.57) if side else width
            size = max(1, height - 7)
            start = max(0, pos - size + 1)
            for i in (
                range(start, min(len(lines), start + size))
                if not (detail or help_open)
                else []
            ):
                put(
                    5 + i - start,
                    (("› " if pos == i else "  ") + lines[i])[: split - 1],
                    curses.A_REVERSE if i == pos else 0,
                )
            if detail or help_open or side:
                offset = 0 if detail or help_open else split
                wrapped = [
                    s
                    for v in description
                    for s in textwrap.wrap(redact(v), max(8, width - offset - 3))
                ]
                for j, line in enumerate(wrapped[:size]):
                    try:
                        screen.addnstr(
                            5 + j,
                            offset,
                            "".join(
                                c
                                if c.isprintable() and (not ascii_mode or c.isascii())
                                else "?"
                                for c in line
                            ),
                            max(1, width - offset - 1),
                        )
                    except curses.error:
                        pass
            put(
                height - 1,
                f" {pos + 1}/{len(lines)}   ← → Tab  •  ↑ ↓ j k  •  Enter folder  •  Esc back  •  Ctrl+G hide  •  q quit",
                curses.A_BOLD,
            )
            screen.refresh()
            ch = screen.getch()
            if ch in (ord("q"), ord("Q")):
                break
            if ch == 7:
                hidden = True
                continue
            if ch in (curses.KEY_LEFT, curses.KEY_RIGHT, 9, ord("h"), ord("l")):
                index = (
                    index + (-1 if ch in (curses.KEY_LEFT, ord("h")) else 1)
                ) % len(pages)
                pos = 0
                selected = None
            if ch in (curses.KEY_DOWN, ord("j"), curses.KEY_NPAGE):
                pos += size if ch == curses.KEY_NPAGE else 1
            if ch in (curses.KEY_UP, ord("k"), curses.KEY_PPAGE):
                pos -= size if ch == curses.KEY_PPAGE else 1
            if ch == ord("m"):
                index, pos, selected, detail = 1, 0, None, False
            if ch == curses.KEY_HOME:
                pos = 0
            if ch == curses.KEY_END:
                pos = len(lines) - 1
            if ch == 12:
                screen.clearok(True)
            if ch == ord("?"):
                help_open = not help_open
            if ch in (ord("p"), ord("r"), ord("x")):
                write(
                    runs.folder(run["id"]) / "control",
                    {"p": "pause", "r": "resume", "x": "cancel"}[chr(ch)],
                )
            if ch in (10, 13, curses.KEY_ENTER) and (
                index != 1 or selected is not None
            ):
                detail = not detail
            if ch == 27:
                detail = help_open = False
                selected = None
                pos = 0
            if (
                ch in (10, 13, curses.KEY_ENTER)
                and index == 1
                and selected is None
                and pos < len(paths)
            ):
                selected = list(paths)[pos]
                pos = 0

    try:
        curses.wrapper(loop)
    except curses.error as exc:
        raise ValueError("Use dashboard --menu on this terminal") from exc
