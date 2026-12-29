"""Offline transport tests. No network, credentials or model invocation."""

import json
import os
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

sys.path.insert(
    0,
    str(
        Path(__file__).resolve().parents[1]
        / "plugins/repo-guard/skills/review-repo/scripts"
    ),
)
from repo_guard import broker, panel, reports, terminal


class Provider(unittest.TestCase):
    def test_api_contracts(self):
        for name in ("openai", "azure", "anthropic"):
            with self.subTest(provider=name):
                params = Namespace(
                    provider=name,
                    model="test-model",
                    max_output=512,
                    budget=20000,
                    input_rate=1,
                    output_rate=2,
                    timeout=45,
                    isolated=False,
                )
                broker.configure(params)
                message = json.dumps(
                    {"verdict": "verified", "evidence": "token=SECRET-CANARY"}
                )
                api = {
                    "id": "session",
                    "usage": {"prompt_tokens": 20, "completion_tokens": 10},
                    "choices": [
                        {"finish_reason": "stop", "message": {"content": message}}
                    ],
                }
                if name == "anthropic":
                    api = {
                        "id": "session",
                        "stop_reason": "end_turn",
                        "usage": {"input_tokens": 20, "output_tokens": 10},
                        "content": [{"type": "text", "text": message}],
                    }
                env = {
                    "OPENAI_API_KEY": "mock",
                    "ANTHROPIC_API_KEY": "mock",
                    "AZURE_OPENAI_RESOURCE": "example",
                }
                with (
                    patch.dict(os.environ, env),
                    patch.object(broker.http.client, "HTTPSConnection") as conn,
                    patch.object(
                        broker.subprocess, "check_output", return_value=b"mock"
                    ) as az,
                ):
                    response = conn.return_value.getresponse.return_value
                    response.status = 200
                    response.read.return_value = json.dumps(api).encode()
                    vote = panel.worker(
                        "triage",
                        "finding",
                        {"evidence": "redacted"},
                        params,
                        lambda _: None,
                    )
                    self.assertEqual(vote["verdict"], "verified")
                    self.assertEqual(broker.token_count(vote), 30)
                    self.assertNotIn("SECRET-CANARY", str(vote))
                    req = conn.return_value.request.call_args.args
                    self.assertEqual(req[0], "POST")
                    self.assertNotIn("tools", json.loads(req[2]))
                    self.assertEqual(
                        conn.call_args.args[0],
                        {
                            "azure": "example.openai.azure.com",
                            "openai": "api.openai.com",
                            "anthropic": "api.anthropic.com",
                        }[name],
                    )
                    if name == "azure":
                        az.assert_called_once()
                        self.assertIn("get-access-token", az.call_args.args[0])
                    review = {"votes": [vote] * 3, "rates": [1, 2]}
                    broker.account(review)
                    self.assertAlmostEqual(review["estimated_usd"], 0.00012)
                    self.assertEqual(
                        panel.vote_result("finding", review["votes"]), "needs-review"
                    )
                    response.status = 302
                    with self.assertRaises(ValueError):
                        broker.exchange(name, "test-model", {}, 1)

    def test_reject_partial(self):
        data = {
            "id": "session",
            "usage": {},
            "choices": [{"finish_reason": "length", "message": {"content": "{}"}}],
        }
        with self.assertRaises(ValueError):
            broker.transform(
                "response", {"raw": json.dumps(data), "provider": "openai"}, False
            )
        with self.assertRaises(ValueError):
            broker.reserve(
                Namespace(max_output=512, budget=20000),
                {"panels": [{"votes": [{"usage": None}]}]},
                {},
            )

    def test_no_isolation_fallback(self):
        with (
            patch.object(
                broker.subprocess, "check_output", side_effect=FileNotFoundError
            ),
            self.assertRaises(FileNotFoundError),
        ):
            broker.transform("request", {}, True)

    def test_atomic_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            with (
                patch.object(reports.os, "replace", side_effect=OSError),
                self.assertRaises(OSError),
            ):
                reports.write(Path(tmp) / "report.json", "test")
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_live_panels(self):
        data = {
            "rows": [{"path": "file.py"}],
            "panels": [
                {
                    "target": "abc",
                    "started": 1,
                    "result": "verified",
                    "votes": [
                        {"actor": "triage", "state": "done", "verdict": "verified"}
                    ],
                    "timeline": [[2, "triage", "reviewing"]],
                }
            ],
        }
        paths = {"/": ["file.py"]}
        self.assertIn("file.py", terminal.content(data, "Map", paths, "/")[0])
        self.assertIn("reviewing", terminal.content(data, "Activity", paths)[0])
        self.assertIn("verified", terminal.content(data, "Votes", paths)[1])
