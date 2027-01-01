"""CSP-24. Skor dua pasang observasi dengan kunci manusia yang sama."""

import argparse
import json
from pathlib import Path

from compare import compare, observations


def score(truth, cases):
    if (
        not truth
        or truth.keys() != cases.keys()
        or set(truth.values()) - {"verified", "unsupported", "needs-review"}
    ):
        raise ValueError("Kunci rujukan harus mencakup semua ID dan hanya ID observasi")
    result = dict(tp=0, tn=0, fp=0, fn=0, pending=0, correct=0, unresolved_reference=0)
    for key, expected in truth.items():
        actual = cases[key]["status"]
        result["correct"] += actual == expected
        result["pending"] += actual == "needs-review"
        if expected == "needs-review":
            result["unresolved_reference"] += 1
        elif actual != "needs-review":
            if expected == "verified":
                result["tp" if actual == "verified" else "fn"] += 1
            else:
                result["tn" if actual == "unsupported" else "fp"] += 1
    for error, correct in (("fp", "tn"), ("fn", "tp")):
        total = result[error] + result[correct]
        result[error + "_rate"] = result[error] / total if total else None
    return result


def evaluate(reference, first, second):
    if any(len(pair) != 2 for pair in (first, second)):
        raise ValueError("Perlu dua observasi terpisah per produk")
    result = []
    for left, right in zip(first, second):
        same = compare(left, right)
        for doc, name in ((left, "first"), (right, "second")):
            if any(doc[k] != reference[k] for k in ("revision", "input_sha256")):
                raise ValueError("Revisi atau laporan tidak cocok dengan kunci manusia")
            same[name].update(score(reference["answers"], observations(doc)))
        result.append(same)
    consistency = []
    for pair in (first, second):
        if any(pair[0][k] != pair[1][k] for k in ("provider", "model", "version")):
            raise ValueError("Provider, model atau versi berubah antarputaran")
        consistency.append(compare(*pair)["matching_decisions"])
    return {"rounds": result, "consistent": consistency}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("guard", nargs=2, type=Path)
    parser.add_argument("other", nargs=2, type=Path)
    args = parser.parse_args()
    if len({path.resolve() for path in args.guard + args.other}) != 4:
        parser.error("Gunakan empat berkas observasi berbeda")

    def load(path):
        return json.loads(path.read_bytes())

    print(
        json.dumps(
            evaluate(
                load(args.reference),
                list(map(load, args.guard)),
                list(map(load, args.other)),
            ),
            indent=2,
        )
    )
