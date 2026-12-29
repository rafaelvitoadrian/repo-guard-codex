"""Exercise changing, unchanged, and closed pull request responses without a token."""

import sys
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import call, patch

sys.path.insert(
    0,
    str(
        Path(__file__).resolve().parents[1]
        / "plugins/repo-guard/skills/review-repo/scripts"
    ),
)
from repo_guard import pull


class Poll(unittest.TestCase):
    def test_automatic_refresh(self):
        args = Namespace(number=5, checks=7, output="output")
        refs = [
            ("b", "a", "open"),
            ("b", "a", "open"),
            ("b", "c", "open"),
            ("b", "c", "closed"),
        ]
        with (
            patch.object(pull, "refs", side_effect=refs),
            patch.object(pull, "ensure_local"),
            patch.object(pull.time, "sleep") as wait,
            patch.object(pull, "ci", return_value=0) as review,
        ):
            self.assertEqual(pull.review_pr(args), 0)
            self.assertEqual(wait.call_args_list, [call(60)] * 3)
            self.assertEqual(
                [arg.args[0].head for arg in review.call_args_list], ["a", "c"]
            )

    def test_reject_invalid_revision(self):
        with patch.object(
            pull.subprocess, "check_output", return_value=b'["bad","bad","open"]'
        ), self.assertRaises(ValueError):
            pull.refs(1)
