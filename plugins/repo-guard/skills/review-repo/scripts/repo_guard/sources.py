"""Persetujuan lokal untuk membaca deklarasi Git pada setiap triase pilihan."""

import json
from datetime import datetime, timezone, timedelta

from . import runs
from .inputs import blob, commit, local, safe_path, tree
from .metadata import redact
from .reports import save


def registry():
    path = runs.root() / "approved-deployments.json"
    entries = json.loads(local(path)) if path.exists() else {}
    if not isinstance(entries, dict) or len(entries) > 12 or redact(entries) != entries:
        raise ValueError("Daftar sumber deployment tidak valid")
    for name, days in entries.items():
        if (
            safe_path(name) != name
            or not name.endswith(".json")
            or type(days) is not int
            or not 1 <= days <= 90
        ):
            raise ValueError("Gunakan deklarasi Git JSON dengan usia 1–90 hari")
    return path, entries


def manage(args):
    if not args.approve and not args.revoke:
        if args.days is not None:
            raise ValueError("--days memerlukan --approve")
        print(json.dumps(registry()[1], indent=2))
        return
    runs.root().mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = runs.root() / "sources.lock"
    with lock.open("x"):
        try:
            path, entries = registry()
            name = safe_path(args.approve or args.revoke)
            if args.approve:
                days = args.days if args.days is not None else 7
                if (
                    not name.endswith(".json")
                    or name not in tree(commit("HEAD"))
                    or redact(name) != name
                    or not 1 <= days <= 90
                    or len(set(entries) | {name}) > 12
                ):
                    raise ValueError("Pilih hingga 12 berkas JSON Git, usia 1–90 hari")
                entries[name] = days
            elif args.days is not None:
                raise ValueError("--days memerlukan --approve")
            else:
                entries.pop(name, None)
            save(path, entries)
        finally:
            lock.unlink()
    print(json.dumps(entries, indent=2))


def approved(run, index):
    from .contextual import facts

    entries = registry()[1]
    if not entries:
        raise ValueError("Belum ada sumber deployment yang disetujui")
    now = datetime.now(timezone.utc)
    result = []
    for name, days in entries.items():
        if name not in index or index[name][1] > 65536:
            raise ValueError("Sumber deployment hilang atau terlalu besar")
        raw = blob(index[name])
        doc = json.loads(raw)
        if (
            not doc.get("environment")
            or not doc.get("observed_at")
            or not isinstance(doc.get("facts"), dict)
        ):
            raise ValueError("Sumber memerlukan environment, observed_at dan facts")
        observed = datetime.fromisoformat(doc["observed_at"].replace("Z", "+00:00"))
        if not observed.tzinfo or not timedelta() <= now - observed <= timedelta(
            days=days
        ):
            raise ValueError("Waktu observasi kedaluwarsa atau tidak valid")
        for item in facts(raw, name, index[name][0], "git", run):
            item.update(revision=run["rev"], retrieved_at=now.isoformat())
            result.append(item)
    run["approved_sources"] = entries
    return result


def check_current(run):
    if "approved_sources" not in run:
        return
    if registry()[1] != run["approved_sources"]:
        raise ValueError("Izin deployment berubah. Mulai triase baru.")
    approved(dict(run), tree(run["rev"]))
