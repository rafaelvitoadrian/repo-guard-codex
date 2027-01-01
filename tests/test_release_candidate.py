"""Offline qualification for checklist 34, 37 and 47. Never publish or call a real model."""

import io
import json
import os
import sys
import unittest
from argparse import Namespace
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import test_review as base
import test_v6 as six

sys.path.insert(0, str(base.CLI.parent))
sys.path.insert(0, str(Path(__file__).parent / "qualification"))
import compare
import observe
import prepare
from repo_guard import broker, capabilities, feedback, integration, onboarding, panel


class CandidateTests(unittest.TestCase):
    setUp = base.Review.setUp
    git = base.Review.git
    proc = base.Review.proc
    cli = base.Review.cli
    commit = base.Review.commit
    fake = six.Release.fake
    state = base.Review.state
    latest = base.Review.latest

    def test_comparison_rejects_invalid_observations(self):
        self.repo = self.repo.parent / "measured"
        prepare.prepare(self.repo)
        self.cli(
            "triage",
            "reports/retention.sarif",
            "--source",
            "--doc",
            "POLICY.md",
            "--agents",
            "1",
            "--rounds",
            "1",
            "--budget",
            "30000",
            "--send",
            env=self.fake(),
        )
        folder = self.latest().parent / "report"
        result = observe.collect(folder, "simulated")
        self.assertTrue(result["cases"][0]["export_consistent"])
        self.assertEqual(compare.compare(result, result)["matching_decisions"], 1)
        for changes in (
            {"failed_sessions": 1},
            {"input_sha256": "a" * 64},
            {"revision": "a" * 40},
            {"mode": "live"},
            {"version": " "},
            {"tokens": -1},
        ):
            with self.assertRaises(ValueError):
                compare.compare(result, dict(result, **changes))
        (folder / "REPORT.md").write_text("changed")
        with self.assertRaisesRegex(ValueError, "checksum"):
            observe.collect(folder, "simulated")

    def test_provider_failure_stops_queued_reviews(self):
        for marker, expected in (
            ("401 Unauthorized", "auth"),
            ("429 Too Many Requests", "quota"),
            ("403 Forbidden", "access"),
        ):
            with self.subTest(marker=marker):
                env = self.fake()
                counter = self.repo / "attempts.txt"
                counter.write_text("")
                (self.repo / "codex").write_text(
                    "#!/usr/bin/env python3\n"
                    "import pathlib, sys\n"
                    "sys.stdin.read()\n"
                    "with pathlib.Path(__file__).with_name('attempts.txt').open('a') as out: out.write('x')\n"
                    f"print({marker!r}, file=sys.stderr)\n"
                    "sys.exit(1)\n"
                )
                self.cli(
                    "triage",
                    "reports",
                    "--source",
                    "--send",
                    "--agents",
                    "1",
                    "--rounds",
                    "1",
                    env=env,
                    code=2,
                )
                self.assertEqual(counter.read_text(), "x")
                state = self.state()
                self.assertEqual(state["rows"][0]["status"], "needs-review")
                self.assertEqual(state["progress"]["stage"], "incomplete")
                export = json.loads(
                    (self.latest().parent / "report" / "verified.json").read_text()
                )
                self.assertFalse(export["stamp"]["complete"])
                self.assertEqual(export["rows"], [])
                self.assertEqual(export["stamp"]["verification"]["failed_sessions"], 1)
                self.assertEqual(
                    export["stamp"]["verification"]["cancelled_sessions"], 2
                )
                votes = state["panels"][-1]["votes"]
                self.assertEqual(votes[0]["provider_error"], expected)
                self.assertEqual(state["progress"]["withheld"], len(votes) - 1)
                self.assertGreater(len(votes), 1)
                self.assertTrue(all(v["state"] == "cancelled" for v in votes[1:]))
                metrics = capabilities.metrics(state["panels"][-1])
                self.assertEqual(metrics["provider_errors"], [expected])
                self.assertEqual(metrics["failed_responses"], 1)
                self.assertEqual(metrics["cancelled_before_submission"], 2)

    def test_providers_preflight(self):
        with patch.dict(
            os.environ, {"OPENAI_API_KEY": "mock-secret-never-output"}, clear=True
        ):
            self.assertEqual(set(capabilities.matrix()), set(broker.PROVIDERS))
            check = capabilities.matrix("openai")["openai"]
            self.assertNotIn("mock-secret-never-output", str(check))
            self.assertEqual(check["local_check"], "present")
            self.assertEqual(check["remote_auth"], "not checked")
            self.assertFalse(check["fast_mode"])
            self.assertIn(
                "ANTHROPIC_API_KEY",
                capabilities.inspect_provider("anthropic")["missing"],
            )
        with patch.dict(
            os.environ,
            {
                "ANTHROPIC_FEDERATION_RULE_ID": "demo",
                "ANTHROPIC_API_KEY": "do-not-fallback",
            },
            clear=True,
        ):
            self.assertIn(
                "ANTHROPIC_ORGANIZATION_ID",
                capabilities.inspect_provider("anthropic")["missing"],
            )
        with (
            patch("shutil.which", return_value="/bin/codex"),
            patch("subprocess.run") as cmd,
        ):
            self.assertEqual(
                capabilities.inspect_provider("codex")["local_check"], "present"
            )
            self.assertEqual(cmd.call_args.args[0], ["codex", "login", "status"])
        self.cli(
            "providers",
            "--check",
            "openai",
            env=dict(os.environ, OPENAI_API_KEY=""),
            code=2,
        )

    def test_model_options(self):
        for name, spec in capabilities.matrix().items():
            params = Namespace(
                provider=name,
                model="demo",
                reasoning="low",
                isolated=False,
                max_output=256,
                budget=4000,
                input_rate=None,
                output_rate=None,
            )
            if spec["reasoning"]:
                broker.configure(params)
            else:
                with self.assertRaises(ValueError):
                    broker.configure(params)
            params.reasoning = None
            params.model = "../invalid"
            with self.assertRaises(ValueError):
                broker.configure(params)
            params.model = "demo"
            params.output_rate = 2
            with self.assertRaises(ValueError):
                broker.configure(params)
        self.cli("triage", "reports", "--fast", code=2)

    def test_reported_model_and_unknown_price(self):
        args = Namespace(
            provider="openai", model="demo", isolated=False, max_output=128, timeout=30
        )
        doc = {
            "id": "demo",
            "model": "demo-2026-01",
            "usage": {"prompt_tokens": 5, "completion_tokens": 3},
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {
                        "content": json.dumps(
                            {"verdict": "verified", "evidence": "demo"}
                        )
                    },
                }
            ],
        }
        with patch.object(broker, "exchange", return_value=json.dumps(doc)):
            vote = panel.worker("triage", "finding", {}, args, lambda _: None)
        p = {
            "votes": [vote],
            "model": "demo",
            "provider": "openai",
            "result": "verified",
            "started": 1,
            "finished": 4,
        }
        metrics = capabilities.metrics(p)
        self.assertEqual(metrics["reported_models"], ["demo-2026-01"])
        self.assertEqual(metrics["requested_model"], "demo")
        self.assertIsNone(metrics["estimated_usd"])
        self.assertEqual(metrics["duration_seconds"], 3)
        self.assertIsNone(capabilities.reported_model("sk-fakecredentialexample"))
        p["rates"] = [2, 3]
        broker.account(p)
        self.assertAlmostEqual(capabilities.metrics(p)["estimated_usd"], 0.000019)

    def test_start_routes(self):
        for i, labels in enumerate(onboarding.MODES, 1):
            for option in (str(i), *labels):
                state = onboarding.plan(option, True, True)
                self.assertEqual(state["mode"], labels[0])
                self.assertFalse(state["sent_fields"])
        menu = json.loads(self.cli("start", "Jalankan", "Repo", "Guard"))
        self.assertEqual(len(menu["options"]), 6)
        self.assertEqual(menu["count"], 1)
        self.assertEqual(
            json.loads(self.cli("start", "Repo Guard, triase laporan"))["mode"],
            "Vulnerability Triage",
        )
        self.cli("start", "Jalankan Repo Guard; anything else", code=2)
        self.assertFalse((self.repo / ".git/repo-guard").exists())

    def test_start_empty_and_untrusted_folder(self):
        (self.repo / "reports").rename(self.repo / "outside")
        output = json.loads(self.cli("start"))
        self.assertIn("arsitektur", output["verification"])
        self.assertEqual(output["suggested"], "Threat Model")
        if os.name == "posix":
            (self.repo / "reports").symlink_to(self.repo / "outside")
            self.assertEqual(json.loads(self.cli("start"))["count"], 0)

    def test_same_sarif_and_revision(self):
        a = prepare.prepare(self.repo.parent / "first")
        b = prepare.prepare(self.repo.parent / "second")
        self.assertEqual(a, b)
        self.repo = self.repo.parent / "first"
        preview = self.cli(
            "triage",
            "reports/retention.sarif",
            "--source",
            "--doc",
            "POLICY.md",
            "--agents",
            "1",
            "--rounds",
            "1",
        )
        self.assertIn("3 codex sessions", preview)
        self.assertEqual(self.state()["rows"][0]["status"], "needs-review")
        self.assertFalse(self.state().get("panels"))
        self.assertEqual(a["revision"], self.state()["rev"])

    def test_summary_without_lines_and_with_limit(self):
        path = self.repo / "sample.py"
        path.write_text("".join(f"test line {i}\n" for i in range(21)))
        head = self.commit()
        rows = [
            {
                "id": f"{i:016x}",
                "path": "sample.py",
                "line": i + 1,
                "status": "verified",
                "severity": "high",
                "location_check": "line-present",
                "confidence": "high",
                "reviews": [{}, {}],
            }
            for i in range(21)
        ]
        data = {
            "base": self.base,
            "rev": head,
            "rows": rows,
            "policy": {"threshold": "high", "blocked": [r["id"] for r in rows]},
            "delta": {"added": [r["id"] for r in rows]},
            "patch_messages": {
                rows[0]["id"]: "Regression failed - never echo arbitrary text"
            },
        }
        for base_sha, expected in [(head, 0), (self.base, 20)]:
            data["base"] = base_sha
            out = io.StringIO()
            with (
                redirect_stdout(out),
                patch.dict(
                    os.environ,
                    {
                        "GIT_DIR": str(self.repo / ".git"),
                        "GIT_WORK_TREE": str(self.repo),
                    },
                ),
            ):
                planned = integration.comments(data, 4, False, verified=True)
            self.assertEqual(len(planned), expected)
            self.assertIn(f"{expected} komentar inline", out.getvalue())
            self.assertIn("test-failed 1", out.getvalue())
            self.assertNotIn("arbitrary text", out.getvalue())
        tests = feedback.test_summary(
            {
                "automatic_tests": {
                    "status": "tested",
                    "before": 1,
                    "after": 0,
                    "coverage": {"added": 5, "executed": 3},
                }
            }
        )
        self.assertIn("3/5", tests)
        self.assertIn("1/1", tests)

    def test_repeat_publication_and_stale_base(self):
        run = {"base": "a" * 40, "rev": "b" * 40}
        posts = []

        def gh(args, input):
            if "--method" in args:
                posts.append(json.loads(input))
                return b""
            if not posts:
                return b""
            return posts[0]["body"].encode()

        with (
            patch(
                "repo_guard.pull.refs", return_value=(run["base"], run["rev"], "open")
            ) as refs,
            patch("subprocess.check_output", side_effect=gh),
        ):
            for _ in range(2):
                integration.publish_comments(run, 1, [], "synthetic summary")
            self.assertEqual(len(posts), 1)
            refs.return_value = ("c" * 40, run["rev"], "open")
            with self.assertRaises(ValueError):
                integration.publish_comments(run, 1, [], "other summary")
            self.assertEqual(len(posts), 1)

    def test_summary_and_suggestion_in_one_flow(self):
        src = self.repo / "sample.py"
        src.write_text(src.read_text().replace("return 30", "return 30  # demo"))
        rev = self.commit()
        env = self.fake()
        self.cli(
            "ci-review",
            "--source",
            "--send",
            "--base",
            self.base,
            "--evidence",
            "POLICY.md",
            "--output",
            "out",
            env=env,
        )
        self.cli("draft", "latest", "--evidence", "POLICY.md", "--send", env=env)
        gh = self.repo / "gh"
        gh.write_text("""#!/usr/bin/env python3
from pathlib import Path
import json,sys,os
f=Path("posts")
entries=f.read_text() if f.is_file() else ""
if "--method" in sys.argv:
    with f.open("a") as out:
        out.write(sys.stdin.read()+"\\n")
elif "--paginate" in sys.argv:
    for line in entries.splitlines():
        data=json.loads(line)
        print(data["body"])
        for c in data["comments"]: print(c["body"])
else:
    print(json.dumps([os.environ["BASE"],os.environ["HEAD_SHA"],"open"]))
""")
        gh.chmod(0o700)
        env.update(BASE=self.base, HEAD_SHA=rev)
        for _ in range(2):
            self.cli("review-pr", "latest", "2", "--synthetic", "--publish", env=env)
            self.cli(
                "suggest-pr",
                "latest",
                "2",
                "--synthetic",
                "--panel-approved",
                "--publish",
                env=env,
            )
        posts = [
            json.loads(line) for line in (self.repo / "posts").read_text().splitlines()
        ]
        self.assertEqual(len(posts), 2)
        for p in posts:
            self.assertIn(feedback.SYNTHETIC, p["body"])
            self.assertIn(feedback.SYNTHETIC, p["comments"][0]["body"])
            self.assertEqual(p["commit_id"], rev)
        self.assertIn("return 7", posts[-1]["comments"][0]["body"])
