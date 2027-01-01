"""v7 integration with temporary repositories and offline reviewers."""

import json
import os
import shutil
import sys
import unittest
from unittest.mock import patch

import test_review as base
import test_v6 as old

sys.path.insert(0, str(base.CLI.parent))
from repo_guard import contextual, panel


class Upgrade(unittest.TestCase):
    setUp = base.Review.setUp
    git = base.Review.git
    proc = base.Review.proc
    cli = base.Review.cli
    commit = base.Review.commit
    state = base.Review.state
    latest = base.Review.latest
    row = base.Review.row
    votes = base.Review.votes
    fake = old.Release.fake

    def fixture(self, two=False):
        row = dict(
            json.loads(self.report.read_text())[0],
            severity="high",
            impact="Longer retention",
            recommendation="Use 7 days",
            root_cause="demo",
        )
        rows = [row]
        if two:
            (self.repo / "other.py").write_text((self.repo / "sample.py").read_text())
            self.git("add", "other.py")
            rows.append(dict(row, path="other.py"))
        self.report.write_text(json.dumps(rows))
        self.commit()

    def test_effective_severity_and_locations(self):
        self.fixture(True)
        self.cli("triage", "reports", "--source", "--send", env=self.fake())
        self.cli("gate", "latest", "--fail-on", "high")
        self.cli("gate", "latest", "--fail-on", "low", code=3)
        self.cli("suggest-patches", "latest", "--select", "high", code=2)
        folder = self.latest().parent / "report"
        doc = json.loads((folder / "verified.json").read_text())
        self.assertEqual(doc["stamp"]["severity"], {"low": 2})
        self.assertEqual(
            [
                json.loads(s)
                for s in (folder / "verified.jsonl").read_text().splitlines()
            ],
            doc["rows"],
        )
        for name in ("verified.sarif", "results.sarif"):
            props = json.loads((folder / name).read_text())["runs"][0]["results"][0][
                "properties"
            ]
            self.assertEqual(
                (props["severity"], props["source_severity"]), ("low", "high")
            )
        for text in ["Lokasi terkait", "Longer retention", "Use 7 days", "keyakinan"]:
            self.assertIn(text, (folder / "VERIFIED.md").read_text())

    def test_escalate_quick(self):
        self.cli("review", base.REPORT, "--effort", "quick")
        self.votes()
        self.assertNotEqual(self.row()["status"], "verified")
        self.cli(
            "panel",
            "latest",
            self.row()["id"],
            "--source",
            "--read",
            "POLICY.md",
            "--send",
            env=self.fake(),
        )
        self.assertEqual(self.row()["status"], "verified")
        self.assertEqual(self.row()["location_check"], "line-present")
        self.assertTrue(self.state()["panels"][-1]["ranges"])
        self.cli(
            "triage",
            "reports",
            "--source",
            "--read",
            "../unauthorized",
            "--send",
            env=self.fake(),
            code=2,
        )

    def test_expansion_retry_is_bounded(self):
        votes = [
            {
                "state": "done",
                "verdict": "needs-review",
                "session": "first",
                "evidence": "READ a",
                "usage": {"input": 3},
            },
            {
                "state": "done",
                "session": "second",
                "verdict": "verified",
                "usage": {"input": 7},
            },
        ]
        payload = {
            "source": "short",
            "extended": "long",
            "related": {"a": "yes", "b": "no"},
        }
        with patch.object(panel, "worker", side_effect=votes) as worker:
            answer = contextual.review(
                "triage", "finding", payload, None, lambda _: None
            )
        self.assertEqual(worker.call_count, 2)
        self.assertNotIn("related", worker.call_args_list[0].args[2])
        self.assertEqual(
            worker.call_args.args[2], {"source": "long", "related": {"a": "yes"}}
        )
        self.assertEqual(answer["usage"]["input"], 10)
        self.assertEqual(answer["first_session"], "first")

    def test_partial_drafts_preserve_success(self):
        self.fixture(True)
        env = self.fake()
        self.cli("triage", "reports", "--source", "--send", env=env)
        self.cli(
            "draft",
            "latest",
            "--send",
            "--evidence",
            "POLICY.md",
            "--agents",
            "2",
            env=env,
            code=3,
        )
        s = self.state()
        self.assertEqual({a["state"] for a in s["attempts"]}, {"validated", "failed"})
        self.assertEqual(len(s["patch"]["parts"]), 1)
        self.assertEqual(s["patch"]["decision"], "pending")
        raw = (self.latest().parent / "patches/SEC-001.patch").read_text()
        self.assertIn("Tests: not run", raw)
        self.assertEqual(self.git("diff"), "")

    def test_worktree_untouched(self):
        self.cli("triage", "reports")
        self.votes()
        path = self.repo / "sample.py"
        path.write_text("uncommitted\n")
        self.cli(
            "draft",
            "latest",
            "--evidence",
            "POLICY.md",
            "--send",
            env=self.fake(),
            code=2,
        )
        self.assertEqual(path.read_text(), "uncommitted\n")

    @unittest.skipUnless(
        shutil.which("bwrap") and os.getenv("RG_BWRAP_TESTS"),
        "opt in on Linux with bubblewrap",
    )
    def test_draft_with_regression(self):
        self.cli("triage", "reports")
        self.votes()
        self.cli(
            "draft",
            "latest",
            "--send",
            "--evidence",
            "POLICY.md",
            "--test-json",
            '["python3","-m","unittest","test_policy"]',
            env=self.fake(),
        )
        for result in [
            self.state()["attempts"][0]["test"],
            self.state()["patch"]["automatic_tests"],
        ]:
            self.assertNotEqual(result["before"], 0)
            self.assertEqual(result["after"], 0)
            self.assertGreater(result["coverage"]["executed"], 0)

    def test_declared_context(self):
        (self.repo / "deploy.json").write_text(
            '{"days":7,"unrelated":"do not preserve"}'
        )
        self.git("add", "deploy.json")
        self.commit()
        (self.repo / "wiki").write_text('{"owner":"ops","facts":{"days":30}}')
        (self.repo / "ctx").write_text(
            '{"environment":"dev","facts":{},"requires":{"DEMO-RETENTION":{"days":7}}}'
        )
        self.cli("context", "--set", "ctx")
        args = [
            "triage",
            "reports",
            "--deployment",
            "auto",
            "--connector-export",
            "wiki",
        ]
        self.cli(*args)
        self.assertEqual(self.row()["conditions"][0]["result"], "conflict")
        self.assertNotIn("do not preserve", json.dumps(self.state()))
        self.cli(*args, "--resolve-fact", "days=deploy.json:0")
        self.assertEqual(self.row()["conditions"][0]["result"], "met")
        self.assertEqual(self.row()["conditions"][0]["sources"][1]["owner"], "ops")
        self.cli(*args, "--resolve-fact", "days=connector-1:0")
        self.assertEqual(
            self.row()["conditions"][0]["result"], "unknown"
        )  # Connector alone cannot prove absence.
        self.assertEqual(self.row()["deployment"], "mismatch")

    def test_receipt_and_handoff(self):
        self.fixture()
        self.cli(
            "ci-review",
            "--source",
            "--send",
            "--evidence",
            "POLICY.md",
            "--output",
            "out",
            env=self.fake(),
        )
        meta = json.loads(self.cli("receipt", "out", "0"))
        self.assertEqual((meta["verdict"], meta["low"], meta["high"]), ("pass", 1, 0))
        env = dict(os.environ, REPO_GUARD_HOME=str(self.repo.parent / "handoff"))
        self.cli("restore", "out", meta["report_sha256"], env=env)
        self.assertIn(self.row()["id"], self.cli("show", "latest", env=env))
        (self.repo / "POLICY.md").write_text("new\n")
        self.commit()
        self.cli(
            "restore",
            "out",
            meta["report_sha256"],
            env=dict(env, REPO_GUARD_HOME=str(self.repo.parent / "stale")),
            code=2,
        )
        self.git("checkout", "-q", "HEAD~1")
        (self.repo / "out/report.json").write_text("{}")
        self.cli(
            "restore",
            "out",
            meta["report_sha256"],
            env=dict(env, REPO_GUARD_HOME=str(self.repo.parent / "tampered")),
            code=2,
        )

    def test_missing_vote(self):
        self.cli(
            "ci-review",
            "--source",
            "--send",
            "--evidence",
            "POLICY.md",
            "--output",
            "out",
            env=self.fake(FAIL_ROLE="independent-verifier"),
            code=2,
        )
        stamp = json.loads((self.repo / "out/report.json").read_text())["stamp"]
        self.assertFalse(stamp["complete"])
        self.assertEqual(stamp["verification"]["incomplete"], [self.row()["id"]])
        self.assertEqual(stamp["verification"]["failed_sessions"], 1)
        self.assertEqual(self.row()["status"], "needs-review")
        self.assertFalse(
            json.loads(self.cli("receipt", "out", "2", code=2))["report_sha256"]
        )

    def test_private_export(self):
        self.fixture()
        self.cli("triage", "reports")
        self.votes()
        env = self.fake()
        args = ["private-export", "latest", "--output", "masked"]
        index = next(
            int(k)
            for k, v in json.loads(self.cli(*args))["fields"].items()
            if v == "Longer retention"
        )
        (self.repo / "codex").write_text(
            old.REVIEWER.replace(
                'if "author" in r:',
                f'if "privacy" in r:\n    vote="reviewed"\n    evidence="[{index}]"\nelif "author" in r:',
            )
        )
        self.cli(*args, "--send", env=env)
        self.assertNotIn(
            "Longer retention", (self.repo / "masked/verified.jsonl").read_text()
        )
        self.assertIn("Longer retention", self.latest().read_text())
        self.assertIn("Repo Guard", self.cli("remind", "--once"))

    def test_ci_feedback_without_publishing(self):
        src = self.repo / "sample.py"
        src.write_text(src.read_text().replace("return 30", "return 30  # reviewed"))
        head = self.commit()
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
            "--fail-on",
            "low",
            env=env,
            code=3,
        )
        self.assertEqual(
            json.loads(self.cli("receipt", "out", "3", code=3))["verdict"], "fail"
        )
        preview = self.cli("review-pr", "latest", "42", env=env)
        self.assertIn("verified **low**", preview)
        self.assertIn("blocked", preview)
        self.cli("draft", "latest", "--evidence", "POLICY.md", "--send", env=env)
        gh = self.repo / "gh"
        gh.write_text(
            "#!/bin/sh\nprintf '%s\\n' '"
            + json.dumps([self.base, head, "open"])
            + "'\n"
        )
        gh.chmod(0o700)
        self.assertIn(
            "return 7",
            self.cli("suggest-pr", "latest", "42", "--panel-approved", env=env),
        )
        self.assertEqual(self.state()["patch"]["decision"], "pending")

    def test_empty_input_receipt(self):
        self.cli("ci", "--reports-dir", "absent", "--output", "empty")
        self.assertEqual(
            json.loads(self.cli("receipt", "empty", "0"))["skipped"], "true"
        )

    def test_large_map_keeps_named_files(self):
        from repo_guard import monitor

        index = {f"area/{i}": ("oid", i + 1) for i in range(400)}
        with patch.object(monitor, "tree", return_value=index):
            result = monitor.tiles({"rev": "head", "rows": [{"path": "area/0"}]})
        self.assertIn("area/0", result)
        self.assertLess(len(result), 240)
        self.assertEqual(sum(result.values()), sum(v[1] for v in index.values()))
