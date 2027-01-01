"""ACL, retensi dan minimisasi dashboard organisasi."""

import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

import test_review as base

sys.path.insert(0, str(base.CLI.parent))
from repo_guard import organization as org


class Organization(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = self.root / "acl.json"
        self.db = self.config.with_suffix(".sqlite3")
        self.acl = {
            "Alpha": dict(root="/one", readers=["owner", "user"], days=7, metrics=True),
            "Beta": dict(root="/two", readers=["owner"], days=7),
        }
        self.save()
        self.run_data = {
            "id": org.datetime.now(org.timezone.utc).strftime(
                "%Y%m%dT%H%M%S%fZ-a12345"
            ),
            "stage": "complete",
            "rev": "a" * 40,
            "rows": [{"status": "verified"}],
            "panels": [
                {
                    "kind": "finding",
                    "started": 20,
                    "finished": 23,
                    "votes": [
                        {
                            "state": "failed",
                            "usage": {"input_tokens": 24, "output_tokens": 6},
                            "evidence": "private-evidence",
                        }
                    ],
                }
            ],
        }

    def save(self):
        self.config.write_text(json.dumps(self.acl))

    def sync(self, name, **kw):
        with patch.object(org, "git", return_value=self.acl[name]["root"].encode()):
            org.update(self.config, name, dict(self.run_data, **kw))

    def page(self, user, query=""):
        with patch.dict(os.environ, REPO_GUARD_DASHBOARD=str(self.config)):
            status = []
            result = org.application(
                dict(
                    REMOTE_USER=user,
                    REQUEST_METHOD="GET",
                    HTTP_REMOTE_USER="owner",
                    QUERY_STRING=query,
                ),
                lambda s, headers: status.append(s),
            )
            return status[0], result[0].decode()

    def test_access_and_expiry(self):
        self.sync("Alpha")
        self.sync("Beta", rev="b" * 40, rows=[{"status": "unsupported"}])
        link = "report=Beta&journal=" + self.run_data["id"]
        self.assertIn("b" * 40, self.page("owner", link)[1])
        self.assertNotIn("bbbbbbbb", self.page("user", link)[1])
        self.assertEqual(self.page("")[0], "403 Forbidden")
        self.assertNotIn("Beta", self.page("user")[1])
        self.assertNotIn("bbbbbbbb", self.page("user", "report=Beta")[1])
        self.assertEqual(
            self.page("user", "report=Beta"), self.page("user", "report=missing")
        )
        self.assertIn("bbbbbbbb", self.page("owner", "status=unsupported")[1])
        self.assertNotIn("aaaaaaaa", self.page("owner", "status=unsupported")[1])
        self.assertNotIn("bbbbbbbb", self.page("owner", "project=Alpha")[1])
        self.acl["Alpha"]["readers"] = []
        self.save()
        self.assertNotIn("Alpha", self.page("user")[1])
        with patch.object(org.time, "time", return_value=org.time.time() + 8 * 86400):
            self.assertNotIn("bbbbbbbb", self.page("owner")[1])
            org.update(self.config, "Beta")
            self.assertRaises(ValueError, self.sync, "Beta")
        with sqlite3.connect(self.db) as db:
            self.assertEqual(
                db.execute("SELECT project FROM reviews").fetchall(), [("Alpha",)]
            )

    def test_minimal_usage(self):
        with patch.object(org, "metrics", side_effect=AssertionError):
            self.sync("Beta")
        self.assertFalse(org.visible(self.config, "owner", "")[-1])
        self.sync("Alpha")
        self.sync("Alpha")
        totals = org.visible(self.config, "user", "")[-1]
        self.assertEqual(
            (
                totals["reviews"],
                totals["tokens"],
                totals["failures"],
                totals["seconds"],
            ),
            (1, 30, 1, 3),
        )
        self.assertNotIn(b"private-evidence", self.db.read_bytes())
        self.acl["Alpha"]["metrics"] = False
        self.save()
        self.assertFalse(org.visible(self.config, "user", "")[-1])
        org.update(self.config, "Alpha")
        self.assertNotIn(b'"tokens"', self.db.read_bytes())
        org.update(self.config, "Alpha", purge=True)
        self.assertFalse(org.visible(self.config, "user", "")[-2])

    def test_invalid(self):
        self.assertRaises(ValueError, self.sync, "Alpha", sensitive=True)
        self.assertRaises(ValueError, self.sync, "Alpha", rev="<script>")
        self.assertRaises(ValueError, self.sync, "Alpha", stage="import")
        with patch.object(org, "git", return_value=b"/two"):
            self.assertRaises(
                ValueError, org.update, self.config, "Alpha", self.run_data
            )
        self.acl["Alpha"]["metrics"] = "false"
        self.save()
        self.assertEqual(self.page("owner")[0], "503 Service Unavailable")


class Sync(unittest.TestCase):
    setUp = base.Review.setUp
    git = base.Review.git
    proc = base.Review.proc
    cli = base.Review.cli
    commit = base.Review.commit

    def test_cli(self):
        cfg = self.repo.parent / "config.json"
        cfg.write_text(
            json.dumps(
                {"Demo": dict(root=str(self.repo.resolve()), readers=["qa"], days=1)}
            )
        )
        self.cli("triage", "reports")
        self.cli("organization", cfg, "Demo", "--sync", "latest")
        self.assertTrue(org.visible(cfg, "qa", "")[-2])
        self.cli("organization", cfg, "Demo", "--purge")
        self.assertFalse(org.visible(cfg, "qa", "")[-2])
