"""Build a fixed synthetic Git input. No execution of project code or model calls."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def prepare(target):
    here = Path(__file__).resolve().parent
    target = Path(target).resolve()
    target.mkdir(mode=0o700, exist_ok=False)
    reports = target / "reports"
    reports.mkdir()
    for name, src in [
        ("POLICY.md", "POLICY.md"),
        ("sample.py", "sample.py"),
        ("test_policy.py", "test_policy.py.in"),
    ]:
        value = (here.parent / "fixture" / src).read_text(encoding="utf8")
        (target / name).write_bytes(value.encode())
    data = (here / "retention.sarif").read_text(encoding="utf8").encode()
    (reports / "retention.sarif").write_bytes(data)
    with tempfile.TemporaryDirectory() as home:
        env = {
            "PATH": os.environ["PATH"],
            "HOME": home,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Demo",
            "GIT_COMMITTER_NAME": "Demo",
            "GIT_AUTHOR_EMAIL": "demo@example.org",
            "GIT_COMMITTER_EMAIL": "demo@example.org",
            "GIT_AUTHOR_DATE": "2025-01-01T00:00:00Z",
            "GIT_COMMITTER_DATE": "2025-01-01T00:00:00Z",
        }

        def git(*args):
            return subprocess.check_output(
                ["git", *args], cwd=target, env=env, text=True
            ).strip()

        git("init", "-q", "-b", "demo", "--object-format=sha1")
        git(
            "add",
            "--",
            "reports/retention.sarif",
            "sample.py",
            "test_policy.py",
            "POLICY.md",
        )
        git("commit", "-qm", "Synthetic retention policy")
        revision = git("rev-parse", "HEAD")
    return {"revision": revision, "input_sha256": hashlib.sha256(data).hexdigest()}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Choose a NEW directory for the synthetic checkout")
    print(json.dumps(prepare(sys.argv[1]), indent=2))
