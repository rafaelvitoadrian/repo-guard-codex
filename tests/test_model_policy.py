"""Simulasi transport lokal. Tak ada login, panggilan inference atau kunci nyata."""

import io
import json
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import test_review as base

sys.path.insert(0, str(base.CLI.parent))
sys.path.insert(0, str(Path(__file__).parent / "qualification"))
import observe
import prepare
from repo_guard import broker, capabilities, cli, lifecycle, model_policy


class Policy(unittest.TestCase):
    setUp = base.Review.setUp
    git = base.Review.git
    proc = base.Review.proc
    commit = base.Review.commit
    state = base.Review.state
    latest = base.Review.latest

    def run_panel(
        self, *options, statuses=(200, 200, 200), code=0, gateway=None, cost=None
    ):
        args = [
            "guard",
            "triage",
            "reports",
            "--source",
            "--doc",
            "POLICY.md",
            "--agents",
            "1",
            "--rounds",
            "1",
            "--send",
            "--provider",
            "gateway" if gateway else "openai",
            "--model",
            "gpt-4.1",
            "--input-rate",
            "2",
            "--output-rate",
            "3",
            *options,
        ]
        requests = []
        queue = iter(statuses)

        class Transport:
            def __init__(self, host, **kwargs):
                self.status = next(queue)

            def request(self, method, path, body, headers):
                requests.append(json.loads(body))

            def getresponse(self):
                return self

            def read(self, size):
                return json.dumps(
                    {
                        "id": f"fixture-{len(requests)}",
                        "model": requests[-1]["model"],
                        "service_tier": "default",
                        "usage": {
                            "prompt_tokens": 10,
                            "completion_tokens": 5,
                            "prompt_tokens_details": {"cached_tokens": 7},
                            "cost": cost,
                        },
                        "choices": [
                            {
                                "finish_reason": "stop",
                                "message": {
                                    "content": json.dumps(
                                        {
                                            "verdict": "verified",
                                            "severity": "low",
                                            "evidence": "Retensi.",
                                        }
                                    )
                                },
                            }
                        ],
                    }
                ).encode()

            def close(self):
                pass

        env = {
            "OPENAI_API_KEY": "mock-key-canary",
            "REPO_GUARD_GATEWAY": gateway or "",
            "REPO_GUARD_GATEWAY_KEY": "mock-key-canary",
        }
        output = io.StringIO()
        wd = Path.cwd()
        try:
            os.chdir(self.repo)
            with (
                patch.object(sys, "argv", args),
                patch.dict(os.environ, env),
                patch.object(broker.http.client, "HTTPSConnection", Transport),
                redirect_stdout(output),
                redirect_stderr(output),
            ):
                self.assertEqual(cli.main(), code, output.getvalue())
        finally:
            os.chdir(wd)
        self.assertNotIn("mock-key-canary", output.getvalue())
        if requests:
            self.assertNotIn("mock-key-canary", str(self.state()))
        return requests

    def test_priority_and_auto_same_fixture(self):
        self.repo = self.repo.parent / "demo"
        prepare.prepare(self.repo)
        self.assertIn("gpt-4.1", capabilities.matrix()["openai"]["fast_models"])
        for fast in (False, True):
            requests = self.run_panel(*(["--fast"] if fast else []))
            result = observe.collect(self.latest().parent / "report", "simulated")
            self.assertTrue(result["cases"][0]["export_consistent"])
            self.assertEqual(result["tokens"], 45)
            self.assertEqual(len(requests), 3)
            self.assertTrue(
                all(
                    r.get("service_tier") == ("priority" if fast else None)
                    for r in requests
                )
            )
            self.assertEqual(result["requested_mode"], "priority" if fast else "auto")
            self.assertEqual(result["reported_modes"], ["default"])
            self.assertEqual(result["cached_tokens"], 21)
            self.assertGreaterEqual(result["duration_seconds"], 0)
            self.assertIsNone(result["cost_usd"])

    def test_reject_invalid_before_submission(self):
        for params in (
            ["--fast", "--model", "other"],
            ["--fast", "--reasoning", "high"],
            ["--fast", "--input-rate", "0"],
            ["--budget-usd", "nan"],
            ["--fallback", "openai:other"],
            ["--budget", "50000", "--fallback", "anthropic:unapproved"],
            ["--budget", "50000", "--fallback", "openai:gpt-4.1"],
            ["--budget", "50000", "--fallback", "openai:other", "--sealed"],
            ["--budget", "50000", "--fallback", "openai:other", "--fast"],
            ["--budget", "50000", "--fallback", "openai:sk-secret1234567890"],
            [
                "--budget",
                "50000",
                "--fallback",
                "openai:a",
                "--fallback",
                "openai:b",
                "--fallback",
                "openai:c",
            ],
        ):
            with self.subTest(params=params):
                self.assertEqual(self.run_panel(*params, code=2), [])

    def test_fallback_exactly_one_vote_per_role(self):
        requests = self.run_panel(
            "--budget",
            "50000",
            "--fallback",
            "openai:gpt-4.1-mini",
            statuses=(503, 200, 200, 200),
        )
        self.assertEqual(
            [r["model"] for r in requests],
            ["gpt-4.1", "gpt-4.1-mini", "gpt-4.1", "gpt-4.1"],
        )
        run = self.state()
        self.assertEqual(run["panels"][0]["result"], "verified")
        self.assertEqual(len(run["panels"][0]["votes"]), 3)
        summary = lifecycle.stats(run)
        self.assertEqual(summary["unconfirmed_requests"], 1)
        self.assertEqual(summary["known_tokens"], 45)
        self.assertEqual(summary["known_cached_tokens"], 21)
        self.assertEqual(
            summary["model_panels"][0]["requests"][0]["result"], "temporary"
        )
        self.assertIsNone(summary["actual_usd"])

    def test_http_rejections_never_switch(self):
        for status, category in [
            (401, "auth"),
            (403, "access"),
            (429, "quota"),
            (400, "request"),
        ]:
            with self.subTest(status=status):
                requests = self.run_panel(
                    "--budget",
                    "50000",
                    "--fallback",
                    "openai:other",
                    statuses=[status],
                    code=2,
                )
                self.assertEqual(len(requests), 1)
                run = self.state()
                self.assertEqual(run["progress"]["withheld"], 2)
                self.assertEqual(
                    run["panels"][0]["votes"][0]["provider_error"], category
                )
                self.assertEqual(run["rows"][0]["status"], "needs-review")

    def test_exhaustion_and_no_backup(self):
        self.assertEqual(len(self.run_panel(statuses=(503,), code=2)), 1)
        requests = self.run_panel(
            "--budget",
            "50000",
            "--fallback",
            "openai:backup",
            "--fallback",
            "openai:last",
            statuses=(503, 529, 503),
            code=2,
        )
        self.assertEqual(len(requests), 3)
        self.assertEqual(self.state()["progress"]["withheld"], 2)

    def test_dollar_admission_and_reconciliation(self):
        self.assertEqual(self.run_panel("--budget-usd", "0.000001", code=2), [])
        self.assertEqual(self.state()["progress"]["withheld"], 2)
        base_url = "https://openrouter.ai/api/v1"
        self.run_panel(gateway=base_url, cost=0.005)
        run = self.state()
        panel = run["panels"][0]
        self.assertEqual(panel["votes"][0]["actual_usd"], 0.005)
        self.assertEqual(panel["actual_usd"], 0.015)
        self.assertEqual(lifecycle.stats(run)["actual_usd"], 0.015)
        self.assertAlmostEqual(lifecycle.stats(run)["estimated_usd"], 0.000105)
        self.run_panel(gateway="https://gateway.example.org/v1", cost=0.005)
        self.assertIsNone(lifecycle.stats(self.state())["actual_usd"])
        req = self.run_panel(
            "--budget-usd", "0.20", gateway=base_url, cost=0.20, statuses=[200], code=2
        )
        self.assertEqual(len(req), 1)
        self.assertEqual(
            self.state()["panels"][0]["votes"][1]["provider_error"], "budget"
        )

    def test_reservations_shared_and_resume_does_not_recharge(self):
        from argparse import Namespace

        args = Namespace(budget=150, budget_usd=2.0)
        vote = {
            "state": "done",
            "usage": {"input_tokens": 10, "output_tokens": 5},
            "actual_usd": 0.5,
            "estimated_usd": 0.8,
        }
        run = {"panels": [{"votes": [vote, dict(vote, reused=True)]}]}
        ledger = model_policy.Admission(args, run)
        self.assertIsNone(ledger.take(100, 1.0))
        self.assertEqual(ledger.take(100, 1.0), "budget")
        self.assertEqual(ledger.tokens, 115)
        self.assertEqual(ledger.usd, 1.5)
        with self.assertRaises(ValueError):
            model_policy.Admission(args, {"panels": [{"votes": [{}]}]})

    def test_anthropic_counts_cache_once(self):
        raw = {
            "id": "fixture",
            "stop_reason": "end_turn",
            "content": [
                {
                    "type": "text",
                    "text": json.dumps({"verdict": "verified", "evidence": "demo"}),
                }
            ],
            "usage": {
                "input_tokens": 10,
                "output_tokens": 3,
                "cache_read_input_tokens": 7,
                "cache_creation_input_tokens": 2,
            },
        }
        vote = broker.transform(
            "response",
            {"raw": json.dumps(raw), "provider": "anthropic", "options": ["verified"]},
            False,
        )
        self.assertEqual(broker.token_count(vote), 22)
        self.assertEqual(vote["usage"]["cached_input_tokens"], 7)

    def test_prior_failure_cannot_bypass_budget_or_cancellation(self):
        from argparse import Namespace

        from repo_guard import panel

        args = Namespace(
            provider="openai",
            model="demo",
            fallback=["openai:approved"],
            max_output=512,
            timeout=10,
            input_rate=1,
            output_rate=2,
            budget=2000,
            budget_usd=None,
        )
        args.admission = model_policy.Admission(args, {})
        with patch.object(panel, "worker", side_effect=broker.Rejected(503)) as call:
            vote = model_policy.review("triage", "finding", {}, args, lambda _: None)
            self.assertEqual(vote["provider_error"], "budget")
            self.assertEqual(call.call_count, 1)
            self.assertEqual(vote["unconfirmed_reservation"], 1538)
        args.budget = 20000
        args.admission = model_policy.Admission(args, {})
        args.admission.control = self.repo / "control"

        def cancel_before_backup(*_):
            args.admission.control.write_text("cancel")
            raise broker.Rejected(503)

        with patch.object(panel, "worker", side_effect=cancel_before_backup) as call:
            vote = model_policy.review("triage", "finding", {}, args, lambda _: None)
            self.assertEqual(vote["provider_error"], "cancelled")
            self.assertEqual(call.call_count, 1)

    def test_rounds_include_all_charges(self):
        from argparse import Namespace

        from repo_guard import contextual, panel

        args = Namespace(
            provider="gateway",
            model="org/demo",
            timeout=20,
            rounds=2,
            max_output=512,
            input_rate=2,
            output_rate=3,
            budget=20000,
        )
        args.admission = model_policy.Admission(args, {})
        first = {
            "state": "done",
            "verdict": "needs-review",
            "evidence": "READ report",
            "actual_usd": 0.01,
            "usage": {"input_tokens": 10, "output_tokens": 2},
            "session": "a",
        }
        second = dict(first, verdict="verified", session="b", actual_usd=0.025)
        with patch.object(panel, "worker", side_effect=[first, second]):
            vote = contextual.review(
                "triage",
                "finding",
                {"related": {"report": "demo"}},
                args,
                lambda _: None,
            )
        self.assertEqual(broker.token_count(vote), 24)
        self.assertEqual(len(vote["requests"]), 2)
        self.assertAlmostEqual(vote["actual_usd"], 0.035)
        self.assertAlmostEqual(args.admission.usd, 0.035)

    def test_cancelled_second_round_still_counts_first_on_resume(self):
        from argparse import Namespace

        from repo_guard import contextual, panel

        args = Namespace(
            provider="gateway",
            model="org/demo",
            timeout=20,
            rounds=2,
            max_output=512,
            input_rate=2,
            output_rate=3,
            budget=20000,
            budget_usd=0.01,
        )
        args.admission = model_policy.Admission(args, {})
        first = {
            "state": "done",
            "verdict": "needs-review",
            "evidence": "READ report",
            "actual_usd": 0.01,
            "usage": {"input_tokens": 10, "output_tokens": 2},
            "session": "a",
        }
        with patch.object(panel, "worker", return_value=first) as call:
            vote = contextual.review(
                "triage",
                "finding",
                {"related": {"report": "demo"}},
                args,
                lambda _: None,
            )
            self.assertEqual(call.call_count, 1)
        self.assertEqual(vote["state"], "failed")
        self.assertEqual(vote["provider_error"], "budget")
        self.assertEqual(vote["session_ids"], ["a"])
        self.assertEqual(vote["rounds"], 1)
        p = {"kind": "finding", "votes": [vote], "rates": [2, 3]}
        broker.account(p)
        self.assertEqual(p["actual_usd"], 0.01)
        run = {"id": "demo", "stage": "complete", "panels": [p]}
        summary = lifecycle.stats(run)
        self.assertEqual(summary["known_tokens"], 12)
        self.assertEqual(summary["sessions"], 1)
        self.assertEqual(summary["actual_usd"], 0.01)
        self.assertEqual(model_policy.Admission(args, run).take(1234, 0.005), "budget")
