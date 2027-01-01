import json
import unittest
from datetime import datetime, timezone, timedelta

import test_review as base


class Sources(unittest.TestCase):
    setUp = base.Review.setUp
    git = base.Review.git
    proc = base.Review.proc
    cli = base.Review.cli
    commit = base.Review.commit
    state = base.Review.state
    latest = base.Review.latest

    def declaration(self, name, enabled, age=0):
        now = datetime.now(timezone.utc) - timedelta(days=age)
        (self.repo / name).write_text(
            json.dumps(
                {
                    "observed_at": now.isoformat(),
                    "environment": "staging",
                    "facts": {"enabled": enabled},
                    "owner": "qa",
                }
            )
        )
        self.git("add", name)
        self.commit()

    def test_scoped_update_conflict_and_revocation(self):
        (self.repo / "context.json").write_text(
            json.dumps(
                {
                    "environment": "staging",
                    "requires": {"DEMO-RETENTION": {"enabled": True}},
                }
            )
        )
        self.cli("context", "--set", "context.json")
        args = ["triage", "reports", "--approved-deployment"]
        self.cli(*args, code=2)
        self.declaration("a.json", True)
        self.declaration("b.json", False)
        self.cli("deployment-sources", "--approve", "a.json", "--days", "3")
        self.cli(*args)
        run = self.state()
        (claim,) = run["citations"]["enabled"]
        self.assertEqual(claim["revision"], run["rev"])
        self.assertTrue(claim["observed_at"] and claim["retrieved_at"])
        self.assertEqual(claim["path"], "a.json")
        self.assertEqual(run["rows"][0]["status"], "needs-review")
        self.cli("deployment-sources", "--approve", "b.json")
        self.cli(*args)
        self.assertEqual(self.state()["rows"][0]["conditions"][0]["result"], "conflict")
        previous = self.state()["id"]
        self.cli(*args, "--pause-after", "file")
        self.cli("deployment-sources", "--revoke", "a.json")
        self.cli("resume", "latest", code=2)
        output = self.repo / "private"
        self.cli("private-export", previous, "--output", output, code=2)
        self.assertFalse(output.exists())
        self.assertEqual(json.loads(self.cli("deployment-sources")), {"b.json": 7})
        self.cli(*args)
        self.assertEqual(self.state()["rows"][0]["conditions"][0]["result"], "unknown")
        self.declaration("b.json", True, 8)
        self.cli(*args, code=2)
        self.cli(*args, "--sealed", code=2)
        self.cli("deployment-sources", "--approve", "../x.json", code=2)

    def test_measure_declarations(self):
        doc = {
            "required_controls": ["backup", "logging"],
            "services": [
                {"name": "billing", "boundary": "private", "controls": ["logging"]}
            ],
        }
        (self.repo / "inventory.json").write_text(json.dumps(doc))
        r = json.loads(self.cli("controls", "inventory.json", "--strict", code=3))
        self.assertEqual(
            r["coverage"],
            dict(services=1, owners=0, boundaries=1, declared_required=1, expected=2),
        )
        self.assertEqual(r["services"][0]["missing_fields"], ["owner"])
        self.assertEqual(r["services"][0]["not_documented"], ["backup"])
        self.assertIn("Tidak mencari", r["limitations"])
