"""Print only changed checklist rows. Default reference is the frozen RC3 status."""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

BASE = "196f6016ca7ff8ffa99c541a19ebaff09585ad57c53dcde235142df46a51b8e3"
CHECKLIST = Path(__file__).resolve().parents[2] / "docs/checklist-v8.csv"


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))[1:]
    canonical = json.dumps([r[:4] for r in rows], ensure_ascii=True).encode()
    if hashlib.sha256(canonical).hexdigest() != BASE or len(rows) != 57:
        raise ValueError("ID, order, criteria or RC3 baseline changed")
    for row in rows:
        if (
            len(row) != 7
            or not row[4]
            or ((row[3] != row[4] or row[5] or row[6]) and not all(row[5:]))
        ):
            raise ValueError("Every change needs an outcome and evidence")
    return rows


def delta(rows, prior):
    for i, row in enumerate(rows):
        old = prior[i][4:] if prior else [row[3], "", ""]
        if old != row[4:]:
            if not all(row[5:]):
                raise ValueError("Provide a reason and evidence for a regression")
            yield [row[0], row[1], old[0], *row[4:]]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--since", type=Path, help="Earlier copy of docs/checklist-v8.csv")
    p.add_argument("--csv", action="store_true")
    args = p.parse_args()
    changes = list(delta(read(CHECKLIST), read(args.since) if args.since else None))
    if args.csv:
        out = io.StringIO()
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["ID", "Butir", "Sebelum", "Sekarang", "Perubahan", "Bukti"])
        writer.writerows(changes)
        print(out.getvalue(), end="")
    else:
        for key, title, old, new, note, proof in changes:
            print(f"{key} · {title} · {old} → {new}\n  {note} ({proof})")
        if not changes:
            print("Tidak ada perubahan.")
