"""Kontrak GitHub CI, keterlihatan putusan dan isolasi tanpa panggilan penyedia."""

import json
import os
import re
import textwrap
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

import test_review as base
import test_v6 as six
from repo_guard import cli, inputs, metadata, sandbox

policy = six.guard_policy
WORKFLOW = base.ROOT / ".github/workflows/repo-guard.yml"


class Contract(unittest.TestCase):
    setUp = base.Review.setUp
    proc = base.Review.proc
    git = base.Review.git
    cli = base.Review.cli
    commit = base.Review.commit
    fake = six.Release.fake

    @unittest.skipUnless(os.name == "posix", "GitHub Actions memerlukan Bash")
    def test_action_defaults_and_outputs(self):
        action = (base.ROOT / "action.yml").read_text()
        args, body = action.split("outputs:\n", 1)
        outputs, runner = body.split("runs:\n", 1)
        defaults = {
            key: value.strip('"')
            for key, value in re.findall(
                r"^  ([a-z-]+):\n    description: .*\n    default: (.*)$", args, re.M
            )
        }
        self.assertEqual(defaults, {
            "min-confidence": "any", "fail-on": "off", "repository": ".",
            "head": "HEAD", "base": "", "prior-head": "", "reports-dir": "reports",
            "effort": "deep", "require-reports": "false", "strict": "false",
        })
        names = re.findall(r"^  (\w+):$", outputs, re.M)
        self.assertEqual(set(names), set(
            "verdict receipt report withheld skipped findings critical high medium "
            "low info unknown report_sha256 directory".split()
        ))
        for name in names:
            self.assertIn("steps.review.outputs." + name + " }}", outputs)
        bindings = re.findall(r"(RG_\w+): .*inputs\.([a-z-]+) ", runner)
        self.assertEqual({k for _, k in bindings}, set(defaults))
        block = textwrap.dedent(runner.split("      run: |\n", 1)[1])
        tmp = self.repo.parent
        output = tmp / "output"
        env = dict(os.environ, GITHUB_ACTION_PATH=str(base.ROOT),
                   GITHUB_WORKSPACE=str(self.repo), RUNNER_TEMP=str(tmp),
                   GITHUB_OUTPUT=str(output), GITHUB_STEP_SUMMARY=str(tmp / "summary"))

        def replay(code, verdict, **overrides):
            config = {**defaults, **overrides}
            output.write_text("")
            result = subprocess.run(
                ["bash", "-c", block], cwd=self.repo, text=True, capture_output=True,
                env=dict(env, **{k: config[v] for k, v in bindings}),
            )
            self.assertEqual(result.returncode, code, result.stderr)
            record = dict(line.split("=", 1) for line in output.read_text().splitlines())
            self.assertTrue(set(names) <= record.keys())
            self.assertEqual(record["verdict"], verdict)
            self.assertEqual(record["skipped"], str(verdict == "skipped").lower())
            return record

        self.assertEqual(replay(0, "pass")["low"], "1")
        self.assertTrue(replay(3, "fail", **{"fail-on": "low"})["report_sha256"])
        self.assertFalse(replay(0, "skipped", **{"reports-dir": "none"})["report"])
        self.assertFalse(replay(2, "fail", **{
            "reports-dir": "none", "require-reports": "true",
        })["report_sha256"])
        self.report.write_text("[]")
        self.commit()
        self.assertEqual(replay(0, "pass")["findings"], "0")
        self.report.write_text("{")
        self.commit()
        error = replay(2, "fail")
        self.assertFalse(error["report"] or error["report_sha256"])

    def test_workflow_thresholds(self):
        workflow = WORKFLOW.read_text()
        self.assertEqual(workflow.count("needs.policy.outputs.threshold"), 3)
        self.assertEqual(workflow.count("vars.REPO_GUARD_SCHEDULE_FAIL_ON"), 1)
        for special, general, expected in (
            ("low", "critical", "low"),
            ("", "medium", "medium"),
            ("off", "", "off"),
            ("", "", "high"),
        ):
            env = dict(THRESHOLD=general, SCHEDULE_THRESHOLD=special)
            for event in ("schedule", "workflow_dispatch"):
                self.assertEqual(policy.threshold(event, env), expected)
            for event in ("push", "pull_request", "merge_group"):
                self.assertEqual(policy.threshold(event, env), general or "high")
        with self.assertRaises(ValueError):
            policy.threshold("workflow_dispatch", {"SCHEDULE_THRESHOLD": "bad\nx=y"})
        branch = dict(AI="true", GITHUB_REF="refs/heads/dev")
        self.assertFalse(policy.policy({}, "workflow_dispatch", "x/y", branch)["model"])

    def test_metadata_and_panel_on_same_input(self):
        env = dict(AI="true", THRESHOLD="high", SCHEDULE_THRESHOLD="low")
        pr = {"pull_request": {"head": {"repo": {"full_name": "x/y"}}}}
        for name in ("schedule", "workflow_dispatch", "push", "pull_request"):
            event = pr if name == "pull_request" else {}
            decision = policy.policy(event, name, "x/y", env)
            code = 3 if name in ("schedule", "workflow_dispatch") else 0
            for stage in ("ci", "ci-review"):
                if stage == "ci-review" and not decision["model"]:
                    continue
                folder = stage + "-" + name
                more = ["--source", "--send", "--evidence", "POLICY.md"]
                self.cli(
                    stage,
                    "--fail-on", decision["threshold"],
                    "--output", folder,
                    *(more if stage == "ci-review" else []),
                    env=self.fake(), code=code,
                )
                receipt = json.loads(self.cli("receipt", folder, str(code), code=code))
                self.assertEqual(receipt["verdict"], "fail" if code else "pass")
                self.assertEqual(receipt["low"], 1)

    def test_no_codex_downgrade(self):
        for flags in (["--isolated"], ["--sealed", "--send", "--source"]):
            args = cli.parser().parse_args(["triage", "reports", *flags])
            with patch("subprocess.Popen") as popen, self.assertRaisesRegex(
                ValueError, "Codex CLI"
            ):
                cli.dispatch(None, args)
            popen.assert_not_called()
        for system in ("win32", "darwin"):
            with patch.object(sys, "platform", system), self.assertRaisesRegex(
                ValueError, "Linux"
            ):
                cli.dispatch(None, cli.parser().parse_args(["triage", "reports", "--sealed"]))
        with patch("shutil.which", return_value=None), self.assertRaisesRegex(
            ValueError, "bubblewrap"
        ):
            sandbox.sandbox()

    def test_sarif_visibility_and_reimport(self):
        locations = [
            {"physicalLocation": {"artifactLocation": {"uri": "sample.py"},
                                  "region": {"startLine": line}}}
            for line in (1, 3)
        ]
        original = {
            "ruleId": "R",
            "locations": locations,
            "suppressions": [{"kind": "external", "justification": "Arsip"}],
        }

        def read(results):
            doc = json.dumps({"runs": [{"results": results}]}).encode()
            return inputs.merge(metadata.fingerprints(inputs.parse(doc, "f"), None, "quick"))

        first, second = read([original, original])
        self.assertEqual(first["count"], 2)
        self.assertNotEqual(first["id"], second["id"])
        first["location_check"] = "line-present"
        for status in ("unsupported", "verified", "needs-review"):
            first.update(
                status=status,
                reviews=[dict(actor=role, verdict=status, evidence="private text")
                         for role in ("a", "b")],
            )
            doc = metadata.sarif({"rows": [first]})
            self.assertEqual(doc["version"], "2.1.0")
            self.assertNotIn("private text", json.dumps(doc))
            item, = doc["runs"][0]["results"]
            self.assertEqual("suppressions" in item, status == "unsupported")
            item["locations"][0]["physicalLocation"]["region"]["startLine"] += 12
            row, = read([item])
            self.assertEqual(row["status"], "needs-review")
            self.assertEqual(row["id"], first["id"])
            self.assertEqual(row["previous_status"], status)
            self.assertIn("Arsip", row["prior_reasons"])
            self.assertIn(item["properties"]["decision_reason"], row["prior_reasons"])
        first["status"] = "unsupported"
        first["reviews"][0].update(verdict="unsupported", state="failed")
        first["reviews"][1]["verdict"] = "unsupported"
        item, = metadata.sarif({"rows": [first]})["runs"][0]["results"]
        self.assertNotIn("suppressions", item)

    def test_panel_rejection_and_incomplete_upload(self):
        for verdict in ("unsupported", "needs-review"):
            env = self.fake()
            (self.repo / "codex").write_text(
                six.REVIEWER.replace('vote="verified"', 'vote="' + verdict + '"')
            )
            code = 2 if verdict == "needs-review" else 0
            self.cli("ci-review", "--source", "--send", "--evidence", "POLICY.md",
                     "--output", verdict, env=env, code=code)
            folder = self.repo / verdict
            local, = json.loads((folder / "results.sarif").read_text())["runs"][0]["results"]
            self.assertEqual(local["properties"]["status"], verdict)
            receipt = json.loads(self.cli("receipt", verdict, str(code), code=code))
            output = verdict + ".sarif"
            digest = inputs.digest((folder / "report.json").read_bytes())
            self.cli("publishable-sarif", verdict, digest, output, "--panel", code=code)
            if code:
                self.assertFalse(receipt["report_sha256"])
                self.assertFalse((self.repo / output).exists())
            else:
                self.assertTrue(receipt["report_sha256"])
                self.assertEqual(json.loads((self.repo / output).read_text())["runs"][0]["results"], [])

    def test_patch_profile_rejects_unknowns_and_secrets(self):
        self.assertIsNone(policy.test_environment({}))
        self.assertEqual(policy.test_environment({"PATCH_TEST": "unittest"}), {})
        for raw in (
            "[]", "{", '{"NODE_ENV":"test","NODE_ENV":"test"}', '{"CI":true}',
            '{"UNKNOWN":"test"}', '{"NODE_ENV":"secret-fixture"}',
            '{"API_KEY":"secret-fixture"}',
        ):
            with self.assertRaises(ValueError) as error:
                policy.test_environment(dict(PATCH_TEST="unittest", TEST_ENV=raw))
            self.assertNotIn("secret-fixture", str(error.exception))
        with self.assertRaises(ValueError):
            policy.test_environment(dict(TEST_ENV='{"NODE_ENV":"test"}'))

    @unittest.skipUnless(os.getenv("RG_BWRAP_TESTS") and shutil.which("bwrap"), "Linux sandbox")
    def test_delayed_patch_and_isolated_variables(self):
        tmp = self.repo.parent
        (tmp / "trusted").symlink_to(base.ROOT, target_is_directory=True)
        test = self.repo / "test_policy.py"
        test.write_text(test.read_text() + """
    def test_environ(self):
        import os
        self.assertEqual(os.environ["NODE_ENV"], "test")
        self.assertNotIn("FAKE_API_KEY", os.environ)
        self.assertNotIn("GITHUB_TOKEN", os.environ)
        self.assertNotIn("TRUSTED", os.environ)
        self.assertFalse(os.path.exists(".git"))
""")
        env = self.fake(
            GITHUB_WORKSPACE=str(tmp), RUNNER_TEMP=str(tmp),
            REPO_GUARD_HOME=str(tmp / "journal"), HEAD_SHA=self.commit(),
            BASE="", LIMIT="3", MODEL="mock", PROVIDER="codex",
            BUDGET="200000", REASONING="", THRESHOLD="low", MINIMUM="any",
        )
        script = "trusted/.github/guard_stage.sh"

        def stage(phase, code, **extra):
            result = subprocess.run(
                ["bash", script, phase], env=dict(env, **extra), cwd=tmp,
                text=True, capture_output=True,
            )
            self.assertEqual(result.returncode, code, result.stderr)
            return result.stdout

        receipt = json.loads(stage("verify", 3).splitlines()[-1])
        self.assertEqual(receipt["verdict"], "fail")
        self.assertTrue(receipt["report_sha256"])
        stage("propose", 1, THRESHOLD="high")
        # Fresh journal forces an actual handoff between jobs.
        env.update(REVIEW_DIGEST=receipt["report_sha256"], REPO_GUARD_HOME=str(tmp / "next"))
        stage("propose", 0)
        env.update(PATCH_TEST="unittest", TEST_ENV='{"NODE_ENV":"test"}',
                   FAKE_API_KEY="secret-fixture", GITHUB_TOKEN="secret-fixture")
        check = tmp / "trusted/.github/guard_patch_test.py"
        self.proc(sys.executable, "-IB", check, env=dict(env, TRUSTED="false"), code=1)
        log = self.proc(sys.executable, "-IB", check, env=dict(env, TRUSTED="true"))
        self.assertNotIn("secret-fixture", log)
        output = tmp / "patch-review"
        data = json.loads((output / "patch-test.json").read_text())
        self.assertEqual((data["before"], data["after"]), (1, 0))
        self.assertEqual(data["variables"], ["NODE_ENV"])
        for path in output.rglob("*"):
            if path.is_file():
                self.assertNotIn(b"secret-fixture", path.read_bytes())
