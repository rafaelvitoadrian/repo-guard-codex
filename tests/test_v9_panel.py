"""Interaksi lokal v9. Semua input sintetis, tanpa sesi model."""

import json
import os
import subprocess
import sys
import unittest

import test_review as base
import test_panel_app as panel

HOOKS = base.ROOT / "integrations/codex"


class PanelV9(unittest.TestCase):
    git = base.Review.git
    proc = base.Review.proc
    cli = base.Review.cli
    commit = base.Review.commit
    latest = base.Review.latest
    state = base.Review.state
    setUp = panel.PanelApp.setUp
    rpc = panel.PanelApp.rpc
    call = panel.PanelApp.call

    def status(self):
        return self.call("guard_status")["structuredContent"]

    def test_legend_private_and_volatile(self):
        self.cli("triage", "reports", env=self.env)
        run = self.state()
        run["context"] = {"components": {"/": ["private-api"], "private-api": ["db"]}}
        self.latest().write_text(json.dumps(run))
        self.cli("link-panel", env=self.env)
        self.assertNotIn("map", self.status())
        legend = self.cli("link-panel", "--map", env=self.env)
        self.assertNotIn("map", self.call("guard_panel")["structuredContent"])
        data = self.status()
        self.assertNotIn("private-api", json.dumps(data))
        root = data["map"]["nodes"][0]
        self.assertEqual(root["total"], 1)
        self.assertIn(root["links"][0] + ' "private-api"', legend)
        run["rows"][0]["status"] = "unsupported"
        self.latest().write_text(json.dumps(run))
        self.assertEqual(self.status()["map"]["nodes"][0], dict(root, unsupported=1))
        self.cli("link-panel", "--map", env=self.env)
        self.assertNotEqual(self.status()["map"]["nodes"][0]["key"], root["key"])
        run["rows"][0]["cwe"] = ["CWE-798"]
        self.latest().write_text(json.dumps(run))
        self.assertNotIn("map", self.status())
        self.assertNotIn("total", self.status())
        self.latest().write_text("invalid")
        self.assertEqual(self.status()["status"], "unavailable")

    def test_safe_replay(self):
        self.cli("triage", "reports", env=self.env)
        run = self.state()
        run["panels"] = [
            {
                "component": "private-path",
                "timeline": [[1, "triage", "private-text"], [2.5, "triage", "done"]],
                "votes": [
                    {
                        "actor": "triage",
                        "state": "done",
                        "verdict": "verified",
                        "evidence": "private-text",
                        "usage": {
                            "input_tokens": 30,
                            "cached_input_tokens": 10,
                            "output_tokens": 7,
                        },
                    },
                    {"actor": "control-reviewer", "state": "failed"},
                    {"actor": "independent-verifier", "state": "cancelled"},
                    {"actor": "evidence-reviewer", "state": "queued"},
                    {
                        "actor": "private-token",
                        "state": "private-prompt",
                        "verdict": "private-secret",
                        "usage": {"input_tokens": "private-code"},
                    },
                    {"actor": "triage", "state": "done", "reused": True},
                ],
            }
        ]
        self.latest().write_text(json.dumps(run))
        self.cli("link-panel", "--map", env=self.env)
        status = self.status()
        self.assertNotIn("private-", json.dumps(status))
        agents = status["map"]["nodes"][0]["agents"]
        self.assertEqual(
            [a["state"] for a in agents],
            ["done", "failed", "cancelled", "queued", "unknown"],
        )
        self.assertEqual(
            agents[0],
            {
                "role": "triage",
                "state": "done",
                "duration": 1.5,
                "tokens": 37,
                "result": "verified",
            },
        )
        self.assertIsNone(agents[-1]["duration"])
        self.assertIsNone(status["tokens"])
        self.assertEqual(status["sessions"], 5)

    def test_limited_projection(self):
        from repo_guard.panel_map import projection

        link = {"private" + str(i): [] for i in range(125)}
        run = {
            "rows": [],
            "context": {"components": link},
            "panels": [
                {
                    "component": "private-activity",
                    "result": "interrupted",
                    "votes": [{"actor": "triage", "state": "queued"}] * 120,
                }
            ],
        }
        data, _ = projection(run, os.urandom(32))
        self.assertTrue(data["limited"])
        self.assertEqual(data["omitted"], 20)
        self.assertEqual(len(data["nodes"]), 120)
        self.assertEqual(data["nodes"][0]["agents"][0]["state"], "interrupted")
        self.assertNotIn("private", json.dumps(data))

    def test_preferences_reopen(self):
        settings = {
            "theme": "light",
            "ascii": True,
            "reduced_motion": True,
            "reminders": False,
        }
        self.call("guard_settings_update", set=settings)
        self.assertEqual(self.status()["display"], settings)
        cli = json.loads(self.cli("preferences", env=self.env))
        self.assertEqual({key: cli[key] for key in settings}, settings)
        self.cli("preferences", "--set", "theme=dark", env=self.env)
        self.assertEqual(self.status()["display"]["theme"], "dark")
        for key in ("send", "budget_limit", "block_model", "model"):
            self.assertTrue(
                self.call("guard_settings_update", set={key: True})["isError"]
            )

    def invoke(self, cmd, output, code=0):
        args = {
            "hook_event_name": "PostToolUse",
            "tool_name": "Bash",
            "cwd": str(self.repo),
            "tool_input": {"command": cmd},
            "tool_response": {"exit_code": code, "output": output}
            if code is not None
            else output,
        }
        result = self.proc(
            sys.executable,
            "-IB",
            HOOKS / "reminder.py",
            env=self.env,
            data=json.dumps(args),
        )
        self.assertNotIn("private", result)
        return json.loads(result)

    def test_hook_push_pr_fetch(self):
        doc = json.loads((HOOKS / "hooks.json").read_text())
        self.assertEqual(doc["hooks"]["PostToolUse"][0]["matcher"], "^Bash$")
        remote = self.repo.parent / "private.git"
        self.git("init", "--bare", "-q", str(remote))
        self.git("remote", "add", "origin", str(remote))
        push = subprocess.check_output(
            ["git", "push", "origin", "HEAD"],
            cwd=self.repo,
            stderr=subprocess.STDOUT,
            text=True,
        )
        self.assertEqual(self.invoke("git fetch", push), {})
        self.assertEqual(self.invoke("git push", push, 1), {})
        self.assertEqual(self.invoke("git push --dry-run", push), {})
        self.assertIn(
            "push", self.invoke("git push origin HEAD", push)["systemMessage"]
        )
        self.assertEqual(self.invoke("git push origin HEAD", push), {})
        pr = "https://github.com/example/private/pull/1"
        self.assertEqual(self.invoke("gh pr create", pr), {})
        (self.repo / "sample.py").write_text("# second revision")
        self.commit()
        self.assertEqual(self.invoke("gh pr create && git fetch", pr), {})
        self.assertEqual(self.invoke("gh pr create --dry-run", pr), {})
        self.assertIn(
            "pr",
            self.invoke("gh pr create", "Process exited with code 0\n" + pr, None)[
                "systemMessage"
            ],
        )
        self.assertEqual(self.invoke("gh pr create", pr), {})
        self.assertEqual(
            self.cli(
                "remind",
                "--event",
                "push",
                "--event-id",
                self.git("rev-parse", "HEAD").strip(),
                env=self.env,
            ),
            "",
        )
        self.assertFalse(list((self.repo / ".git/repo-guard").glob("*/state.json")))

    def test_disabled(self):
        self.cli("preferences", "--set", "reminders=off", env=self.env)
        self.assertEqual(
            self.invoke("gh pr create", "https://github.com/example/private/pull/2"), {}
        )
        self.assertFalse((self.repo / ".git/repo-guard").exists())
