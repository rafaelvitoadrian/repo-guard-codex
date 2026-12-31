"""One policy for final decisions and their presentation."""

from collections import defaultdict


def effective(row):
    level = row.get("assessed_severity")
    if row.get("status") == "verified" and level and level != "unrated":
        return level
    return row["severity"]


def verified(run):
    for r in run["rows"]:
        if r["status"] == "verified":
            yield dict(r, source_severity=r["severity"], severity=effective(r))


def completeness(run):
    latest = {}
    for p in run.get("panels", []):
        if p["kind"] == "finding":
            latest[p["target"]] = p
    bad = []
    for key, p in latest.items():
        votes = p["votes"]
        if (
            p["result"] not in ("verified", "unsupported")
            or len(votes) < 3
            or any(v["state"] != "done" or not v.get("session") for v in votes)
            or len({v.get("session") for v in votes}) != len(votes)
        ):
            bad.append(key)
    return {
        "panels": len(latest),
        "incomplete": bad,
        "failed_sessions": sum(
            v["state"] == "failed" for p in run.get("panels", []) for v in p["votes"]
        ),
        "cancelled_sessions": sum(
            v["state"] == "cancelled" for p in run.get("panels", []) for v in p["votes"]
        ),
    }


def narrative(run, rows, md, location):
    groups = defaultdict(list)
    for row in rows:
        groups[row.get("evidence_group") or row["id"]].append(row)
    lines = []
    for group in groups.values():
        for index, row in enumerate(group):
            prefix = "Lokasi terkait" if index else "Temuan"
            lines.extend(
                [
                    "",
                    f"{'###' if index else '##'} {prefix} {row['id']} · {md(row['rule'])}",
                    f"{md(location(row))} · {row['severity']} · keyakinan {row.get('confidence', 'unknown')} · sumber {row['source_severity']}",
                ]
            )
            for key, label in (("impact", "Dampak"), ("recommendation", "Rekomendasi")):
                lines.append(f"- {label} · {md(row.get(key, 'Belum dinyatakan'))}")
            lines.append(f"- Deployment · {row.get('deployment', 'unknown')}")
            for item in row.get("conditions", []):
                lines.append(f"- {md(item['key'])} · {item['result']}")
            for vote in row.get("reviews", []):
                lines.append(f"- {md(vote['actor'])} · {md(vote.get('evidence', ''))}")
    return lines
