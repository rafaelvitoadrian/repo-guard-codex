"""Pastikan otorisasi satu percobaan dihormati lintas penulis dan reviewer."""

import sys
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugins/repo-guard/skills/review-repo/scripts"))
from repo_guard import broker, drafts, panel, waves


class PatchQueue(unittest.TestCase):
    def setUp(self):
        self.args = Namespace(
            agents=1,
            budget=250000,
            provider="codex",
            model=None,
            max_output=1024,
            input_rate=None,
            output_rate=None,
            isolated=False,
            timeout=30,
            send=True,
            evidence=str(ROOT / "tests/fixture/POLICY.md"),
        )
        self.run_data = {"rev": "1" * 40}

    def review(self, ledger):
        return waves.review(
            self.args,
            self.run_data,
            "patch",
            "demo",
            [],
            {},
            {"status": "not run"},
            ledger,
        )

    def test_stop_pending_on_refusal(self):
        for code, reason in ((401, "auth"), (403, "access"), (429, "quota")):
            for api in (False, True):
                with (
                    self.subTest(code=code, api=api),
                    patch.object(panel, "worker") as worker,
                ):
                    if api:
                        worker.side_effect = broker.Rejected(code)
                    else:
                        worker.return_value = dict(
                            actor="reviewer",
                            state="failed",
                            provider_error=reason,
                            verdict="needs-review",
                        )
                    ledger = waves.Ledger(self.args, self.run_data)
                    result = self.review(ledger)
                    self.assertEqual(result["result"], "needs-review")
                    self.assertEqual(result["votes"][0]["provider_error"], reason)
                    self.assertEqual(
                        [v["state"] for v in result["votes"]],
                        ["failed", "cancelled", "cancelled"],
                    )
                    self.assertEqual(worker.call_count, 1)
                    self.assertTrue(ledger.stopped.is_set())

    def test_author_stops_reviews(self):
        row = dict(id="test", rule="rule", line=1, path="sample.py", reviews=[])
        ledger = waves.Ledger(self.args, self.run_data)
        attempt = {}
        with patch.object(panel, "worker", side_effect=broker.Rejected(429)) as worker:
            with self.assertRaises(ValueError):
                drafts.request(self.run_data, self.args, row, {}, None, attempt, ledger)
            self.assertEqual(attempt["provider_error"], "quota")
            self.assertTrue(
                all(v["state"] == "cancelled" for v in self.review(ledger)["votes"])
            )
            self.assertEqual(worker.call_count, 1)

    def test_stop_after_unpriced_or_excess_usage(self):
        for usage in (None, {"input_tokens": 249999, "output_tokens": 1}):
            with patch.object(
                panel,
                "worker",
                return_value=dict(
                    state="done",
                    actor="reviewer",
                    usage=usage,
                    session="first",
                    verdict="approve",
                ),
            ) as worker:
                ledger = waves.Ledger(self.args, self.run_data)
                self.assertEqual(self.review(ledger)["result"], "needs-review")
                self.assertEqual(worker.call_count, 1)
