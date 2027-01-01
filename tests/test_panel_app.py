"""Contract tests for local UX and user-selected documents. No hosted sessions."""

import json
import os
import sys
import unittest

import test_review as base

sys.path.insert(0, str(base.CLI.parent))
from repo_guard import bridge


class PanelApp(unittest.TestCase):
    git = base.Review.git
    proc = base.Review.proc
    cli = base.Review.cli
    commit = base.Review.commit
    latest = base.Review.latest
    state = base.Review.state

    def setUp(self):
        base.Review.setUp(self)
        self.env = dict(os.environ, HOME=str(self.repo.parent / "home"))

    def rpc(self, method, **params):
        msg = (
            json.dumps({"id": 7, "jsonrpc": "2.0", "method": method, "params": params})
            + "\n"
        )
        return json.loads(self.cli("mcp", data=msg, env=self.env))

    def call(self, name, **arguments):
        return self.rpc("tools/call", name=name, arguments=arguments)["result"]

    def test_extensions(self):
        config = json.loads((base.ROOT / "plugins/repo-guard/mcp.json").read_text())
        self.assertEqual(config["mcpServers"]["repo-guard"]["type"], "stdio")
        for method, prop in (
            ("initialize", "experimental"),
            ("server/discover", "extensions"),
        ):
            result = self.rpc(method)["result"]
            self.assertEqual(
                result["capabilities"][prop]["openai/settings"], bridge.SETTINGS
            )
        tools = {x["name"]: x for x in self.rpc("tools/list")["result"]["tools"]}
        meta = tools["guard_panel"]["_meta"]
        self.assertEqual(
            {e["type"] for e in meta["openai/ui"]["entrypoints"]}, {"thread", "global"}
        )
        self.assertIn("outputSchema", tools["guard_settings_read"])
        self.assertEqual(
            tools["guard_settings_update"]["_meta"]["ui"]["visibility"], ["app"]
        )
        page = self.rpc("resources/read", uri=meta["ui"]["resourceUri"])["result"][
            "contents"
        ][0]
        self.assertEqual(page["mimeType"], bridge.MIME)
        self.assertIn("ui/initialize", page["text"])
        self.assertEqual(page["_meta"]["ui"]["csp"]["connectDomains"], [])
        self.assertEqual(
            self.rpc("resources/read", uri="file:///etc/hosts")["error"]["code"], -32602
        )

    def test_link_pin_redact_disconnect(self):
        self.assertEqual(
            self.call("guard_panel")["structuredContent"]["status"], "unlinked"
        )
        self.cli("triage", "reports", env=self.env)
        path = self.latest()
        self.cli("link-panel", "latest", env=self.env)
        self.report.write_text("[]")
        self.cli("triage", "reports", env=self.env)
        result = self.call("guard_status")
        self.assertEqual(result["structuredContent"]["pending"], 1)
        for fragment in (
            "sample.py",
            "DEMO-RETENTION",
            path.parent.name,
            str(self.repo),
            "POLICY.md",
        ):
            self.assertNotIn(fragment, json.dumps(result))
        state = json.loads(path.read_text())
        state["rows"][0]["status"] = "verified"
        path.write_text(json.dumps(state))
        self.assertEqual(self.call("guard_status")["structuredContent"]["verified"], 1)
        state["sensitive"] = True
        path.write_text(json.dumps(state))
        self.assertEqual(
            self.call("guard_panel")["structuredContent"]["status"], "unavailable"
        )
        self.cli("link-panel", path.parent.name, env=self.env, code=2)
        self.cli("link-panel", "--disconnect", env=self.env)
        self.assertEqual(
            self.call("guard_status")["structuredContent"]["status"], "unlinked"
        )

    def test_settings_guardrails(self):
        self.cli(
            "preferences",
            "--set",
            "block_model=on",
            "--set",
            "budget_limit=100",
            env=self.env,
        )
        changes = {"theme": "dark", "ascii": True, "reminders": False}
        result = self.call("guard_settings_update", set=changes)["structuredContent"]
        self.assertEqual(result["values"]["theme"], "dark")
        for invalid in (
            {"budget_limit": 0},
            {"block_model": False},
            {"theme": "x"},
            {"ascii": 1},
            {},
            {"theme": "dark", "send": True},
        ):
            self.assertTrue(self.call("guard_settings_update", set=invalid)["isError"])
        self.assertTrue(self.call("guard_panel", run="elsewhere")["isError"])
        doc = json.loads(self.cli("preferences", env=self.env))
        self.assertTrue(doc["block_model"])
        self.assertEqual(doc["budget_limit"], 100)
        self.assertTrue(doc["ascii"])
        self.assertEqual(
            self.call("guard_settings_read")["structuredContent"]["values"],
            result["values"],
        )

    def test_notifications_do_not_write(self):
        event = {
            "jsonrpc": "2.0",
            "method": "tools/call",
            "params": {
                "name": "guard_settings_update",
                "arguments": {"set": {"ascii": True}},
            },
        }
        raw = self.cli(
            "mcp",
            env=self.env,
            data=json.dumps(event)
            + "\n"
            + "x" * 70000
            + "\n"
            + json.dumps({"jsonrpc": "2.0", "id": 4, "method": "ping"})
            + "\n",
        )
        error, pong = map(json.loads, raw.splitlines())
        self.assertEqual(error["error"]["code"], -32700)
        self.assertEqual(pong["result"], {})
        self.assertFalse(
            self.call("guard_settings_read")["structuredContent"]["values"]["ascii"]
        )

    def test_controls_reconciliation(self):
        row = {
            "name": "sample",
            "owner": "qa",
            "boundary": "internal",
            "controls": ["backup"],
        }
        (self.repo / "index.json").write_text(
            json.dumps({"required_controls": ["backup"], "services": [row]})
        )
        other = self.repo / "declared.json"
        args = ["controls", "index.json", "--strict", "--evidence", "declared.json"]
        other.write_text(json.dumps({"services": [row]}))
        self.assertEqual(
            json.loads(self.cli(*args))["services"][0]["status"], "consistent"
        )
        other.write_text(
            json.dumps({"services": [dict(row, owner="ops"), dict(row, name="extra")]})
        )
        result = json.loads(self.cli(*args, code=3))
        self.assertEqual(
            result["services"][0]["comparisons"][0]["conflicting_fields"], ["owner"]
        )
        self.assertEqual(result["unlisted_services"], ["extra"])
        self.cli(*args, "--evidence", "declared.json", code=2)
        other.write_text(json.dumps({"services": [row, row]}))
        self.cli(*args, code=2)
        self.cli("controls", "index.json", "--strict", code=3)

    def test_sarif_snapshot_requires_declared_revision(self):
        doc = json.loads(
            (base.ROOT / "tests/qualification/retention.sarif").read_text()
        )
        report = self.repo / "import.sarif"
        report.write_text(json.dumps(doc))
        args = ["hosted", "--sarif", report]
        summary = json.loads(self.cli(*args))
        self.assertEqual(summary["source"], "local-sarif")
        self.assertFalse(summary["authenticated"])
        self.assertNotIn("sample.py", json.dumps(summary))
        self.cli(*args, "--import-report", code=2)
        args += ["--import-report", "--latest-commit", "HEAD"]
        self.cli(*args, code=2)
        doc["runs"][0]["versionControlProvenance"] = [{"revisionId": "f" * 40}]
        report.write_text(json.dumps(doc))
        self.cli(*args, code=2)
        doc["runs"][0]["versionControlProvenance"] = [{"revisionId": self.base}]
        report.write_text(json.dumps(doc))
        summary = json.loads(self.cli(*args))
        run = self.state()
        self.assertEqual(run["source_snapshot"]["sha256"], summary["sha256"])
        self.assertEqual(run["rows"][0]["status"], "needs-review")
        self.assertFalse(run.get("panels"))

    def test_local_provider_evidence(self):
        self.cli("triage", "reports", env=self.env)
        self.cli("providers", "--last-run", "latest", code=2, env=self.env)
        before = self.latest().read_bytes()
        data = json.loads(
            self.cli(
                "providers",
                "--check",
                "openai",
                "--last-run",
                "latest",
                env=dict(self.env, OPENAI_API_KEY="key-not-to-be-shared"),
            )
        )
        self.assertNotIn("key-not-to-be-shared", str(data))
        self.assertFalse(data["openai"]["journal"]["live_probe"])
        self.assertEqual(data["openai"]["journal"]["panels"], [])
        self.assertEqual(before, self.latest().read_bytes())

    def test_direct_onboarding(self):
        result = json.loads(
            self.cli(
                "start",
                "Repo Guard, triase laporan di reports/ secara lokal. Jangan gunakan --send.",
            )
        )
        self.assertEqual(result["mode"], "Vulnerability Triage")
        self.assertFalse(result["sends_data"])
        self.cli("start", "triage reports --send", code=2)
        self.assertFalse((self.repo / ".git/repo-guard").exists())
