import os
import pathlib
import subprocess
import sys
import tempfile

import pexpect

root = pathlib.Path(__file__).resolve().parents[2]
cli = str(root / "plugins/repo-guard/skills/review-repo/scripts/guard.py")
with tempfile.TemporaryDirectory() as td:
    d = pathlib.Path(td) / "t"
    subprocess.run(
        [sys.executable, "-IB", str(root / "tests/qualification/prepare.py"), str(d)],
        check=True,
    )
    p = pexpect.spawn(
        sys.executable,
        ["-IB", cli, "dashboard", "--follow"],
        cwd=str(d),
        env=dict(os.environ, HOME=td, TERM="xterm-256color"),
        encoding="utf8",
        dimensions=(28, 120),
        timeout=16,
    )
    try:
        p.expect("Waiting for a local review")
        p.sendcontrol("g")
        p.expect("Panel hidden")
        subprocess.run(
            [sys.executable, "-IB", cli, "triage", "reports"],
            cwd=d,
            env=dict(os.environ, HOME=td),
            check=True,
            capture_output=True,
        )
        p.sendcontrol("g")
        p.expect("DEMO-RETENTION")
        p.setwinsize(20, 55)
        p.expect("resize for details|Ctrl\\+G")
        p.sendcontrol("g")
        p.expect("Panel hidden")
        p.sendcontrol("g")
        p.expect("DEMO-RETENTION")
        p.send("q")
        p.expect(pexpect.EOF)
        assert len(list((d / ".git/repo-guard").glob("*/state.json"))) == 1
        print("PASS waiting, wide, compact, hide and restore, no repeated review")
    finally:
        p.close(force=True)
