"""Release qualification on synthetic policy reports. No credential or network access."""

import json
import os
import shutil
import sys
import unittest
from argparse import Namespace
from threading import Barrier
from unittest.mock import patch

import test_review as base
import test_v6 as six

sys.path.insert(0, str(base.CLI.parent))
from repo_guard import (
    contextual,
    integration,
    panel,
    proposals,
    tracking,
    waves,
)


class Candidate(unittest.TestCase):
    setUp = base.Review.setUp
    proc = base.Review.proc
    git = base.Review.git
    cli = base.Review.cli
    commit = base.Review.commit
    fake = six.Release.fake
    latest = base.Review.latest
    row = base.Review.row
    state = base.Review.state
    votes = base.Review.votes

    def test_mixed_batch_sensitive_withheld(self):
        original = json.loads(self.report.read_text())[0]
        rows = [
            original,
            dict(
                original,
                rule="CUSTOM",
                other_cwe_ids=["CWE-798"],
                severity="critical",
                impact="password=samplevalue",
            ),
        ]
        self.report.write_text(json.dumps(rows))
        self.commit()
        self.cli("ci", "--output", "results", "--fail-on", "high", code=3)
        info = json.loads(self.cli("receipt", "results", "3", code=3))
        self.assertEqual(info["critical"], 1)
        self.assertEqual(info["withheld"], "true")
        self.assertEqual(info["report_sha256"], "")
        self.assertEqual(info["report"], "")
        for path in (self.repo / "results").iterdir():
            self.assertNotIn("samplevalue", path.read_text())
        self.cli(
            "ci-review",
            "--source",
            "--send",
            "--evidence",
            "POLICY.md",
            "--output",
            "review",
            env=self.fake(),
            code=2,
        )
        self.assertFalse(self.state().get("panels"))
        self.assertEqual(integration.comments(self.state(), 1, True), [])
        self.assertEqual(
            json.loads(self.cli("receipt", "review", "2", code=2))["withheld"], "true"
        )

    def test_sarif_checked_panel(self):
        original = json.loads(self.report.read_text())[0]
        self.report.write_text(json.dumps([dict(original, severity="high")]))
        self.commit()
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
        digest = json.loads(self.cli("receipt", "out", "0"))["report_sha256"]
        args = ["publishable-sarif", "out", digest, "outgoing.sarif"]
        self.cli(*args, code=2)
        (self.repo / "out/verified.sarif").write_text("changed")
        self.cli(*args, "--panel")
        output = json.loads((self.repo / "outgoing.sarif").read_text())
        self.assertEqual(
            output["runs"][0]["results"][0]["properties"]["severity"], "low"
        )
        (self.repo / "out/report.json").write_text("{}")
        self.cli(*args, "--panel", code=2)
        self.cli("receipt", "out", "0", code=2)

    def test_coverage_and_sarif_policy(self):
        self.report.write_text("[]")
        self.commit()
        self.cli("ci", "--output", "empty")
        rec = json.loads(self.cli("receipt", "empty", "0"))
        self.assertEqual(
            json.loads((self.repo / "empty/report.json").read_text())["rows"], []
        )
        self.assertEqual(rec["skipped"], "false")
        self.cli("publishable-sarif", "empty", rec["report_sha256"], "empty.sarif")
        self.git("config", "core.sparseCheckout", "true")
        self.cli("ci", "--output", "partial")
        rec = json.loads(self.cli("receipt", "partial", "0"))
        self.cli(
            "publishable-sarif",
            "partial",
            rec["report_sha256"],
            "partial.sarif",
            code=2,
        )
        self.assertFalse((self.repo / "partial.sarif").exists())
        self.cli("ci", "--reports-dir", "none", "--output", "absent")
        rec = json.loads(self.cli("receipt", "absent", "0"))
        self.assertEqual(rec["verdict"], "skipped")
        self.cli(
            "ci",
            "--reports-dir",
            "none",
            "--require-reports",
            "--output",
            "required",
            code=2,
        )
        self.assertEqual(
            json.loads(self.cli("receipt", "required", "2", code=2))["verdict"], "fail"
        )

    def test_deployment_declarations_and_conflicts(self):
        row = dict(json.loads(self.report.read_text())[0], preconditions={"days": 7})
        self.report.write_text(json.dumps([row]))
        deploy = self.repo / "deploy.json"
        deploy.write_text('{"facts":{"days":30},"all_routes":true}')
        self.git("add", "deploy.json")
        self.commit()
        self.cli("triage", "reports", "--deployment", "auto")
        self.assertEqual(self.row()["conditions"][0]["result"], "not met")
        (self.repo / "wiki.json").write_text('{"owner":"wiki","facts":{"days":7}}')
        self.cli(
            "triage",
            "reports",
            "--deployment",
            "auto",
            "--connector-export",
            "wiki.json",
        )
        self.assertEqual(self.row()["conditions"][0]["result"], "conflict")
        deploy.write_text('{"facts":{"days":30}}')
        self.git("add", "deploy.json")
        self.commit()
        self.cli("triage", "reports", "--deployment", "auto")
        self.assertEqual(self.row()["conditions"][0]["result"], "unknown")

    def test_private_context_ranges_and_resume(self):
        (self.repo / "policy.txt").write_text(
            "x" * 18000 + "\nonly this line\nnot this line\n"
        )
        self.git("add", "policy.txt")
        self.git(
            "-c",
            "user.name=demo",
            "-c",
            "user.email=demo@example.org",
            "commit",
            "-qm",
            "policy",
        )
        args = [
            "triage",
            "reports",
            "--source",
            "--excerpt",
            "policy.txt:2-2",
            "--base",
            self.base,
            "--change-effort",
            "thorough",
        ]
        preview = self.cli(*args)
        self.assertIn("only this line", preview)
        self.assertNotIn("not this line", preview)
        self.assertEqual(self.state()["change_effort"], "thorough")
        self.cli(*args, "--excerpt", "policy.txt:1-400", code=2)
        self.cli(
            *args, "--send", env=self.fake(FAIL_ROLE="independent-verifier"), code=2
        )
        self.cli(
            "batch",
            "latest",
            "--source",
            "--resume-agents",
            "--rounds",
            "3",
            "--send",
            env=self.fake(),
            code=2,
        )
        self.assertIn("POLICY.md", json.loads(self.cli("start"))["documents"])

    def test_standalone_without_git(self):
        self.repo = self.repo.parent / "offline"
        self.repo.mkdir()
        shutil.copy(self.report, self.repo / "input.json")
        env = dict(
            os.environ,
            PATH="/nonexistent",
            REPO_GUARD_HOME=str(self.repo.parent / "private"),
        )
        self.assertIn("Tanpa Git", self.cli("triage", "input.json", env=env))
        self.cli("export", "latest", "out", env=env)
        run = json.loads((self.repo / "out/report.json").read_text())
        self.assertEqual(run["rev"], "unavailable")
        self.assertEqual(run["rows"][0]["status"], "needs-review")
        self.assertTrue(run["input_set"])
        self.cli("draft", "latest", "--evidence", "input.json", env=env, code=2)
        self.cli("triage", "input.json", "--source", env=env, code=2)

    def test_retention_and_usage(self):
        env = dict(os.environ, REPO_GUARD_HOME=str(self.repo.parent / "private"))
        self.cli("triage", "reports", env=env)
        old = json.loads(self.cli("usage", env=env))
        self.cli(
            "triage",
            "reports",
            "--retention",
            "results",
            "--results-dir",
            "final",
            env=env,
        )
        self.assertEqual(json.loads(self.cli("usage", env=env)), old)
        self.assertTrue((self.repo / "final/REPORT.md").exists())
        self.assertFalse((self.repo / "final/state.json").exists())
        self.cli(
            "triage",
            "reports",
            "--retention",
            "results",
            "--results-dir",
            "final",
            env=env,
            code=2,
        )

    def test_versioned_patch_does_not_inherit_decision(self):
        env = self.fake()
        self.cli("triage", "reports")
        self.votes()
        self.assertIn(
            "unittest",
            self.cli("draft", "latest", "--evidence", "POLICY.md", "--suggest-tests"),
        )
        self.cli("draft", "latest", "--evidence", "POLICY.md", "--send", env=env)
        self.cli("patches", "latest", "--mark", "accepted")
        old = self.latest()
        prior = self.state()
        self.cli("new-patch-version", "latest")
        fresh = self.state()
        self.assertEqual(fresh["supersedes"], prior["id"])
        self.assertNotIn("patch", fresh)
        self.assertEqual(json.loads(old.read_text())["patch"]["decision"], "accepted")
        self.assertIn(
            "Belum dijalankan", (old.parent / "report/PATCH_INDEX.md").read_text()
        )
        self.assertTrue((old.parent / "patches/ALL_SECURITY_FIXES.patch").is_file())

    @unittest.skipUnless(
        shutil.which("bwrap") and os.getenv("RG_BWRAP_TESTS"), "Linux sandbox"
    )
    def test_automatic_and_manual_index(self):
        self.cli("triage", "reports")
        self.votes()
        self.cli(
            "draft",
            "latest",
            "--evidence",
            "POLICY.md",
            "--test-json",
            '["python3","-m","unittest","test_policy"]',
            "--send",
            env=self.fake(),
        )
        index = self.latest().parent / "report/PATCH_INDEX.md"
        self.assertNotIn("Belum dijalankan", index.read_text())
        self.assertIn("tes otomatis 1 → 0", index.read_text())
        self.cli(
            "regress",
            "--isolated",
            "latest",
            "--",
            "python3",
            "-m",
            "unittest",
            "test_policy",
        )
        self.assertIn("manual", index.read_text())
        self.assertIn("otomatis", index.read_text())
        self.assertIn("return 30", (self.repo / "sample.py").read_text())

    def test_sensitive_environment_and_config(self):
        env = dict(os.environ, HOME=str(self.repo.parent / "home"))
        self.cli(
            "preferences", "--set", "theme=dark", "--set", "reminders=off", env=env
        )
        self.assertEqual(self.cli("remind", "--once", env=env), "")
        self.cli("preferences", "--set", "send=on", env=env, code=2)
        self.cli("preferences", "--set", "reminders=on", env=env)
        cmd = ["remind", "--event", "pr", "--event-id", "1"]
        self.assertIn("Repo Guard", self.cli(*cmd, env=env))
        self.assertEqual(self.cli(*cmd, env=env), "")
        self.assertEqual(self.cli("remind", "--event", "fetch", env=env), "")
        (self.repo / "controls.json").write_text(
            '{"required_controls":["audit","backup"],"services":[{"name":"demo","controls":["audit"]}]}'
        )
        doc = json.loads(self.cli("controls", "controls.json", env=env))
        self.assertEqual(doc["services"][0]["not_documented"], ["backup"])

    def test_sarif_multiple_locations_and_suppression(self):
        loc = lambda n: {
            "physicalLocation": {
                "artifactLocation": {"uri": "sample.py"},
                "region": {"startLine": n},
            }
        }
        result = {
            "ruleId": "F",
            "locations": [loc(1), loc(3)],
            "suppressions": [{"kind": "external"}],
            "properties": {"preconditions": {"days": 7}},
        }
        self.report.write_text(json.dumps({"runs": [{"results": [result]}]}))
        self.cli("triage", "reports")
        s = self.state()
        self.assertEqual(len(s["rows"]), 2)
        self.assertTrue(
            all(
                r["was_suppressed"] and r["status"] == "needs-review" for r in s["rows"]
            )
        )
        rendered = json.loads(
            (self.latest().parent / "report/results.sarif").read_text()
        )
        self.assertFalse(
            any("suppressions" in r for r in rendered["runs"][0]["results"])
        )
        self.assertEqual(
            rendered["runs"][0]["results"][0]["properties"]["preconditions"],
            {"days": 7},
        )

    def test_explicit_connector(self):
        fake = self.repo / "gh"
        fake.write_text(
            '#!/bin/sh\nprintf \'%s\' \'{"owner":"ops","facts":{"days":7},"observed_at":"2026-01-01"}\'\n'
        )
        fake.chmod(0o700)
        row = dict(json.loads(self.report.read_text())[0], preconditions={"days": 7})
        self.report.write_text(json.dumps([row]))
        arg = ["triage", "reports", "--github-facts"]
        self.cli(*arg, "org/demo@main:deploy.json", code=2)
        self.cli(*arg, "org/demo@" + self.base + ":deploy.json", env=self.fake())
        source = self.row()["conditions"][0]["sources"][0]
        self.assertEqual(source["observed_at"], "2026-01-01")
        self.assertEqual(source["kind"], "connector")
        self.assertEqual(len(source["blob"]), 64)

    def test_parallel_panel(self):
        barrier = Barrier(3)
        args = Namespace(
            agents=3,
            evidence=str(self.repo / "POLICY.md"),
            provider="codex",
            model=None,
            isolated=False,
            budget=None,
            max_output=500,
        )
        ledger = waves.Ledger(args, {})

        def rate(role, *_):
            barrier.wait(timeout=4)
            return {
                "actor": role,
                "state": "done",
                "verdict": "approve",
                "session": role,
            }

        with patch.object(panel, "worker", side_effect=rate):
            result = waves.review(
                args,
                {"rev": self.base},
                "patch",
                "diff",
                [],
                {},
                {"status": "not run"},
                ledger,
            )
        self.assertEqual(result["result"], "approve")

    def test_bounded_independent_context(self):
        data = {"related": {"file-a": "first", "file-b": "second"}}

        def simulated(role, kind, context, args, notify):
            supplied = context.get("related", {})
            order = ["file-a", "file-b"] if role == "triage" else ["file-b", "file-a"]
            if len(supplied) < 2:
                name = "READ " + order[len(supplied)]
            else:
                name = "done"
            return {
                "session": role + str(len(supplied)),
                "state": "done",
                "verdict": "verified" if name == "done" else "needs-review",
                "evidence": name,
                "usage": {"input_tokens": 8, "output_tokens": 4},
            }

        with patch.object(panel, "worker", side_effect=simulated):
            results = [
                contextual.review(
                    role,
                    "finding",
                    data,
                    Namespace(rounds=3, timeout=60),
                    lambda _: None,
                )
                for role in ("triage", "independent-verifier")
            ]
            limited = contextual.review(
                "triage",
                "finding",
                data,
                Namespace(rounds=1, timeout=60),
                lambda _: None,
            )
        self.assertEqual(results[0]["extra_files"], ["file-a", "file-b"])
        self.assertEqual(results[1]["extra_files"], ["file-b", "file-a"])
        self.assertEqual(results[0]["usage"]["input_tokens"], 24)
        self.assertEqual(limited["verdict"], "needs-review")
        self.assertFalse(limited["extra_files"])

    def test_prior_review_only_trusted(self):
        fid = "a" * 16
        comment = {
            "user": {"login": "reviewer[bot]"},
            "side": "RIGHT",
            "path": "sample.py",
            "original_line": 3,
            "original_commit_id": self.base,
            "body": f"Repo Guard · **high**\n<!-- repo-guard-verified:{self.base}:{fid} -->",
        }
        data = [[dict(comment, user={"login": "not-trusted"}), comment]]
        with (
            patch("subprocess.check_output", return_value=json.dumps(data).encode()),
            patch("repo_guard.inputs.git"),
            patch.object(tracking, "tree", return_value={"sample.py": ("oid", 1)}),
        ):
            self.assertEqual(tracking.earlier_comments(4, "unrelated", "head"), ({}, 0))
            rows, gaps = tracking.earlier_comments(4, "reviewer[bot]", "head")
            self.assertEqual(gaps, 0)
            self.assertEqual(rows[fid]["severity"], "high")
            self.assertEqual(rows[fid]["revision"], self.base)

    def test_suggestions_reconstruct_exact_ranges(self):
        old = "a\nb\nc\nd\ne\n"
        new = "a\nB\nC\nd\nE\n"
        diff = proposals.patch_text("f", old, new)
        results = proposals.blocks(
            "f", old, diff, [range(2, 4), range(5, 6)], 2, "head", "fid"
        )
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["start_line"], 2)
        self.assertEqual(results[0]["line"], 3)
        self.assertIn("B\nC", results[0]["body"])
        for content in (
            diff.replace("+B", "+B\u200b"),
            diff.replace("-b", "-x"),
            diff + "unexpected\n",
        ):
            with self.assertRaises(ValueError):
                proposals.blocks("f", old, content, [range(1, 6)], 2, "head", "fid")
        with self.assertRaises(ValueError):
            proposals.blocks("f", old, diff, [range(2, 4)], 2, "head", "fid")

    def test_staged_and_dirty_state(self):
        self.cli("triage", "reports")
        self.votes()
        src = self.repo / "sample.py"
        src.write_text("staged\n")
        self.git("add", "sample.py")
        src.write_text("unstaged\n")
        (self.repo / "new").touch()
        self.cli("suggest-patches", "latest", "--edits", ".", code=2)
        self.assertEqual(self.git("show", ":sample.py"), "staged\n")
        self.assertEqual(src.read_text(), "unstaged\n")
        state = json.loads(self.cli("start"))["workspace"]
        self.assertEqual((state["staged"], state["unstaged"]), (1, 1))
        self.assertGreaterEqual(state["untracked"], 1)

    def test_privacy_chain(self):
        env = self.fake()
        (self.repo / "codex").write_text(
            six.REVIEWER.replace(
                'if "author" in r:',
                'if "privacy" in r:\n    vote="reviewed"\n    evidence="[]"\nelif "author" in r:',
            )
        )
        self.cli(
            "triage", "reports", "--privacy-output", "sanitized", "--source", code=2
        )
        self.assertFalse((self.repo / "sanitized").exists())
        self.cli(
            "triage",
            "reports",
            "--privacy-output",
            "sanitized",
            "--source",
            "--send",
            env=env,
        )
        result = json.loads((self.repo / "sanitized/report.json").read_text())
        self.assertEqual(result["privacy"]["masked"], 0)
        self.assertNotIn(
            result["privacy"]["session"],
            [v["session"] for v in result["panels"][0]["votes"]],
        )

    def test_policy_boundaries(self):
        row = {
            "id": "example",
            "severity": "critical",
            "assessed_severity": "medium",
            "confidence": "medium",
            "status": "verified",
        }
        for level, conf, expected in [
            ("high", "any", False),
            ("medium", "any", True),
            ("medium", "high", False),
            ("off", "any", False),
        ]:
            self.assertEqual(
                integration.gate({"rows": [row]}, level, conf, source=False), expected
            )
        row.update(severity="unknown", status="needs-review", confidence="unknown")
        self.assertTrue(
            integration.gate({"rows": [row]}, "critical", "high", source=False)
        )
        for event in ("push", "merge_group", "workflow_dispatch", "schedule"):
            res = six.guard_policy.policy({}, event, "org/repo", {"AI": "true"})
            self.assertEqual(res["model"], event in ("workflow_dispatch", "schedule"))

    def test_dirty_at_review_restored_before_drafting(self):
        src = self.repo / "sample.py"
        before = src.read_text()
        src.write_text("changed\n")
        self.cli("triage", "reports")
        self.votes()
        src.write_text(before)
        self.cli("draft", "latest", "--evidence", "POLICY.md", code=2)
        report = json.loads((self.latest().parent / "report/report.json").read_text())
        self.assertNotIn("dirty_files", report)
        self.assertEqual(report["workspace"]["unstaged"], 1)

    def test_sarif_rule_sensitive(self):
        from repo_guard import inputs, lifecycle

        for n in (798, 259, 321, 671):
            rule = {"id": "demo", "properties": {"tags": [f"external/cwe/cwe-{n}"]}}
            run = {"tool": {"driver": {"rules": [rule]}}, "results": [{"ruleIndex": 0}]}
            rows = inputs.parse(json.dumps({"runs": [run]}).encode(), "sample")
            self.assertTrue(lifecycle.classify({"rows": rows}))
            run["results"][0]["ruleId"] = "other"
            with self.assertRaises(ValueError):
                inputs.parse(json.dumps({"runs": [run]}).encode(), "sample")

    def test_patch_statuses(self):
        from repo_guard import artifacts, terminal

        row = {"id": "abcd", "status": "verified"}
        for message, state in [
            ("Stale HEAD", "stale"),
            ("Overlapping changes", "conflict"),
            ("Review declined", "declined"),
            ("Combined diff declined", "combined-withheld"),
            ("Regression failed", "test-failed"),
            ("Panel incomplete", "incomplete"),
        ]:
            run = {"rows": [row], "patch_messages": {"abcd": message}}
            self.assertEqual(artifacts.patch_state(run, row), state)
            self.assertIn(f"abcd · {state}", terminal.content(run, "Patches", {}))
        run["patch"] = {"order": ["abcd"], "decision": "accepted"}
        self.assertEqual(artifacts.patch_state(run, row), "untested")
        run["patch"]["automatic_tests"] = {"before": 1, "after": 0}
        self.assertEqual(artifacts.patch_state(run, row), "accepted")
        run["patch"]["decision"] = "rejected"
        self.assertEqual(artifacts.patch_state(run, row), "rejected")

    def test_filtered_mixed_batch(self):
        other = dict(
            json.loads(self.report.read_text())[0],
            rule="CWE-259",
            path="reports/sample.json",
        )
        self.report.write_text(
            json.dumps([json.loads(self.report.read_text())[0], other])
        )
        self.cli("triage", "reports", "--scope", "/")
        self.assertEqual(len(self.state()["rows"]), 1)
        self.assertTrue(self.state()["sensitive"])
        self.cli("batch", "latest", "--source", "--send", env=self.fake(), code=2)
        self.assertFalse(self.state().get("panels"))

    def test_declarations_and_journal_without_automatic_sharing(self):
        self.cli("interview", "--save", data="\n" * 11)
        data = json.loads(self.cli("start"))
        self.assertTrue(data["saved_threat_model"]["current"])
        self.assertFalse(data["saved_threat_model"]["selected"])
        self.assertEqual(data["diff_files"], 0)
        self.assertEqual(
            data["policy_blobs"]["POLICY.md"],
            self.git("rev-parse", "HEAD:POLICY.md").strip(),
        )
        self.assertFalse(data["sends_data"])

    def test_roundtrip_sarif_prior_labels(self):
        result = {
            "ruleId": "demo",
            "level": "note",
            "properties": {"status": "unsupported"},
            "locations": [
                {
                    "physicalLocation": {
                        "artifactLocation": {"uri": "sample.py"},
                        "region": {"startLine": 3},
                    }
                }
            ],
            "suppressions": [{"kind": "external", "status": "accepted"}],
        }
        self.report.write_text(json.dumps({"runs": [{"results": [result]}]}))
        self.cli("triage", "reports")
        before = self.row()
        self.cli("triage", self.latest().parent / "report/results.sarif")
        self.assertEqual(before["id"], self.row()["id"])
        self.assertEqual(self.row()["previous_status"], "unsupported")
        self.assertTrue(self.row()["was_suppressed"])
        self.assertEqual(self.row()["status"], "needs-review")

    def test_prior_review_incomplete_history(self):
        from unittest.mock import Mock

        args = Namespace(number=1, history_author="trusted")
        with (
            patch.object(tracking, "earlier_comments", return_value=({}, 1)),
            patch.object(tracking, "root", return_value=self.repo),
            self.assertRaisesRegex(ValueError, "history incomplete"),
        ):
            tracking.track({"rev": self.base}, args, "reports", Mock())

    def test_manual_only_index(self):
        from repo_guard.reports import patch_notes

        doc = {
            "rev": self.base,
            "rows": [],
            "patch": {
                "files": {"ALL_SECURITY_FIXES.patch": "a" * 64},
                "decision": "pending",
                "order": [],
                "regressions": [{"after": 0, "before": 1, "command": "b" * 64}],
            },
        }
        patch_notes(self.repo, doc)
        output = (self.repo / "PATCH_INDEX.md").read_text()
        self.assertIn("manual", output)
        self.assertIn("sebelum 1 · sesudah 0", output)
        self.assertNotIn("Belum dijalankan", output)

    def test_manual_bundle_status_after_retest(self):
        from repo_guard import artifacts

        row = {"status": "verified", "id": "test"}
        result = {
            "part": "ALL_SECURITY_FIXES.patch",
            "command": "same",
            "before": 1,
            "after": 1,
        }
        patch = {
            "order": ["test"],
            "decision": "accepted",
            "panel": "approve",
            "regressions": [result],
        }
        run = {"patch": patch}
        self.assertEqual(artifacts.patch_state(run, row), "test-failed")
        patch["regressions"].append(dict(result, after=0))
        self.assertEqual(artifacts.patch_state(run, row), "accepted")
        patch["regressions"].append(
            dict(result, after=0, command="different", behavior="changed")
        )
        self.assertEqual(artifacts.patch_state(run, row), "test-failed")

    def test_model_privacy_and_budget_preferences(self):
        env = dict(self.fake(), HOME=str(self.repo.parent / "private"))
        cmd = ["triage", "reports", "--source", "--send", "--budget", "100000"]
        self.cli("preferences", "--set", "block_model=on", env=env)
        self.cli(*cmd, env=env, code=2)
        self.assertFalse((self.repo / ".git/repo-guard").exists())
        self.cli(
            "preferences",
            "--set",
            "block_model=off",
            "--set",
            "budget_limit=5",
            env=env,
        )
        self.cli(*cmd, env=env, code=2)
        self.assertFalse(self.state().get("panels"))
        self.cli("preferences", "--set", "budget_limit=0", env=env)
        self.cli(*cmd, env=env)
        self.assertEqual(self.row()["status"], "verified")

    def test_sarif_justification_is_historical_only(self):
        item = {
            "ruleId": "demo",
            "level": "note",
            "suppressions": [
                {
                    "kind": "external",
                    "justification": "retired rule, password=syntheticvalue",
                }
            ],
        }
        self.report.write_text(json.dumps({"runs": [{"results": [item]}]}))
        self.cli("triage", "reports")
        rendered = (self.latest().parent / "report/results.sarif").read_text()
        self.assertNotIn("syntheticvalue", rendered)
        self.assertIn("retired rule", rendered)
        self.assertNotIn("suppressions", json.loads(rendered)["runs"][0]["results"][0])
        self.assertEqual(self.row()["status"], "needs-review")
