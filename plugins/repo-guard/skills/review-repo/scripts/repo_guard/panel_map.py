"""Ringkasan terbatas untuk panel lokal. Semua nama proyek tetap di terminal."""

import hmac
from collections import Counter, defaultdict

from .evidence import component

ROLES = {
    "triage",
    "independent-verifier",
    "evidence-reviewer",
    "scope-reviewer",
    "regression-reviewer",
    "policy-reviewer",
    "control-reviewer",
    "deployment-reviewer",
}
STATES = {
    "queued",
    "reading",
    "connected",
    "reviewing",
    "processing",
    "reported",
    "preparing",
    "isolating",
    "validating",
    "expanded evidence",
    "running",
    "fallback",
    "done",
    "failed",
    "cancelled",
}
RESULTS = {"verified", "unsupported", "needs-review", "approve", "reject"}
MAX_NODES = 120
MAX_AGENTS = 100
MAX_EDGES = 400


def public_vote(vote, times, interrupted):
    role = vote["actor"]
    state = vote["state"]
    duration = None
    if state in {"done", "failed", "cancelled"}:
        if len(times) >= 2 and times[-1][1] == state:
            start, end = times[0][0], times[-1][0]
            if (
                all(type(t) in (float, int) and 0 <= t < 10**12 for t in (start, end))
                and 0 <= end - start <= 86400
            ):
                duration = round(end - start, 3)
    elif interrupted:
        state = "interrupted"
    usage = vote.get("usage") or {}
    counts = [usage.get(k) for k in ("input_tokens", "output_tokens")]
    tokens = (
        sum(counts)
        if all(type(n) is int and 0 <= n <= 10**12 for n in counts)
        else None
    )
    result = vote.get("verdict")
    return {
        "role": role if role in ROLES else "unknown",
        "state": state if state in STATES or state == "interrupted" else "unknown",
        "result": result if result in RESULTS else None,
        "duration": duration,
        "tokens": tokens,
    }


def projection(run, salt):
    """Prioritaskan aktivitas terbaru. Nama hanya dipakai sebagai kunci lokal."""
    links = run.get("context", {}).get("components", {})
    rows = defaultdict(Counter)
    for row in run["rows"]:
        rows[component(row.get("path"))][row["status"]] += 1

    agents = defaultdict(list)
    omitted = count = 0
    for panel in reversed(run.get("panels", [])):
        name = panel.get("component", "(unknown)")
        times = defaultdict(list)
        for stamp, actor, phase in panel.get("timeline", []):
            times[actor].append((stamp, phase))
        for vote in panel["votes"]:
            if vote.get("reused"):
                continue
            if count >= MAX_AGENTS:
                omitted += 1
                continue
            agents[name].append(
                public_vote(
                    vote, times[vote["actor"]], panel.get("result") == "interrupted"
                )
            )
            count += 1

    names = dict.fromkeys(agents)
    names.update(dict.fromkeys(rows))
    names.update(dict.fromkeys(links))
    for deps in links.values():
        names.update(dict.fromkeys(deps))
    names.update(dict.fromkeys(run.get("scope", {}).get("inventory", {})))
    aliases = {
        name: hmac.digest(salt, name.encode(), "sha256").hex()[:8]
        for name in list(names)[:MAX_NODES]
    }
    if len(set(aliases.values())) != len(aliases):
        raise ValueError("Ulangi penautan untuk membuat alias berbeda")
    nodes = []
    edges = 0
    limited = len(aliases) < len(names)
    for name, key in aliases.items():
        outgoing = []
        for dep in dict.fromkeys(links.get(name, [])):
            if dep not in aliases or edges >= MAX_EDGES:
                limited = True
                continue
            edges += 1
            outgoing.append(aliases[dep])
        stats = rows[name]
        nodes.append(
            {
                "key": key,
                "links": outgoing,
                "total": sum(stats.values()),
                "verified": stats["verified"],
                "unsupported": stats["unsupported"],
                "agents": agents[name],
            }
        )
    return {"nodes": nodes, "limited": limited, "omitted": omitted}, aliases
