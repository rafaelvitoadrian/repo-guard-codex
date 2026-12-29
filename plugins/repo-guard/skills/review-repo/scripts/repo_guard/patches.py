"""Compare ordered patches and combined patch using a disposable Git index."""

import os
import re
import subprocess
import tempfile
from pathlib import Path


def check(folder, base):
    if not re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", base):
        raise ValueError("Expected full baseline commit ID")
    parts = sorted(folder.glob("SEC-*.patch"))
    if not parts or any(
        not re.fullmatch(r"SEC-[0-9]{3}\.patch", p.name) for p in parts
    ):
        raise ValueError("Expected SEC-NNN.patch files in application order")
    combined = folder / "ALL_SECURITY_FIXES.patch"
    if any(p.is_symlink() or not p.is_file() for p in parts + [combined]):
        raise ValueError("Missing or linked patch")
    prefix = subprocess.check_output(["git", "rev-parse", "--show-prefix"]).strip()
    if prefix:
        raise ValueError("Run the patch checker from the repository root")
    with tempfile.TemporaryDirectory() as tmp:
        # Keep temporary trees and patch contents outside the original object store.
        objects = Path(
            subprocess.check_output(["git", "rev-parse", "--git-path", "objects"])
            .decode()
            .strip()
        ).resolve()
        isolated = Path(tmp) / "objects"
        isolated.mkdir()
        alternates = [str(objects)]
        if os.getenv("GIT_ALTERNATE_OBJECT_DIRECTORIES"):
            alternates.append(os.environ["GIT_ALTERNATE_OBJECT_DIRECTORIES"])
        env = dict(
            os.environ,
            GIT_INDEX_FILE=str(Path(tmp) / "index"),
            GIT_OBJECT_DIRECTORY=str(isolated),
            GIT_ALTERNATE_OBJECT_DIRECTORIES=os.pathsep.join(alternates),
        )

        def git(*args):
            return subprocess.check_output(
                ["git", "-c", "core.splitIndex=false", *args], env=env
            ).strip()

        start = git("rev-parse", "--verify", base + "^{tree}")

        def simulate(files):
            git("read-tree", base)
            for p in files:
                git("apply", "--cached", "--check", str(p))
                git("apply", "--cached", str(p))
            end = git("write-tree")
            for p in reversed(files):
                git("apply", "--cached", "--reverse", str(p))
            if git("write-tree") != start:
                raise ValueError("Rollback mismatch")
            return end

        result = simulate(parts)
        if result == start or result != simulate([combined]):
            raise ValueError("Empty change or mismatched patches")
        print("PASS: equivalent changes and reversible patches")
