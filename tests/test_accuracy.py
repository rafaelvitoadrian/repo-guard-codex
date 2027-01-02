import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).parent / "qualification"
sys.path.insert(0, str(HERE))
from accuracy import evaluate, score


class Accuracy(unittest.TestCase):
    def test_pending_and_errors(self):
        truth = dict(a="verified", b="unsupported", c="verified", d="needs-review")
        values = dict(a="unsupported", b="verified", c="needs-review", d="verified")
        s = score(truth, {k: {"status": v} for k, v in values.items()})
        self.assertEqual((s["fp"], s["fn"], s["pending"], s["correct"]), (1, 1, 1, 0))
        self.assertEqual(s["fn_rate"], 1)

    def test_two_runs(self):
        sample = json.loads((HERE / "example.json").read_bytes())
        ref = dict(
            revision=sample["revision"],
            input_sha256=sample["input_sha256"],
            answers={"demo-retention": "verified"},
        )
        pair = [sample, sample]
        result = evaluate(ref, pair, pair)
        self.assertEqual(result["consistent"], [1, 1])
        self.assertIsNone(result["rounds"][0]["first"]["fp_rate"])
        for key, value in (
            ("model", "other"),
            ("mode", "live"),
            ("revision", "1" * 40),
        ):
            with self.assertRaises(ValueError):
                evaluate(ref, pair, [sample, dict(sample, **{key: value})])
        with self.assertRaises(ValueError):
            evaluate(dict(ref, answers={"T4": "verified"}), pair, pair)
