"""Tolok ukur lokal Linux. Jalankan tiap revisi dalam proses baru."""

import hashlib
import json
import os
from pathlib import Path
import platform
import resource
import subprocess
import sys
import tempfile
from time import monotonic


def measure(root, work):
    cli = root / "plugins/repo-guard/skills/review-repo/scripts/guard.py"
    env = dict(
        os.environ,
        HOME=str(work.parent),
        GIT_CONFIG_NOSYSTEM="1",
        GIT_AUTHOR_DATE="2025-01-01T00:00:00Z",
        GIT_COMMITTER_DATE="2025-01-01T00:00:00Z",
    )
    env.pop("REPO_GUARD_HOME", None)
    work.mkdir()
    for i in range(10000):
        path = work / f"module{i // 100:03}/data{i:05}.txt"
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(f"sample {i}\n".encode())
    rows = [
        {
            "path": f"module{i // 100:03}/data{i:05}.txt",
            "line": 1,
            "rule": f"POLICY-{i}",
            "severity": "low",
        }
        for i in range(400)
    ]
    a, b = work / "a.json", work / "b.json"
    a.write_bytes(json.dumps(rows[:250]).encode())
    b.write_bytes(json.dumps(rows[150:]).encode())

    def git(*argv):
        return (
            subprocess.check_output(["git", *argv], env=env, cwd=work).decode().strip()
        )

    git("init", "-q", "-b", "bench")
    git("add", ".")
    git(
        "-c",
        "user.name=Demo",
        "-c",
        "user.email=demo@example.org",
        "commit",
        "-qm",
        "Fixture",
    )
    result = dict(
        revision=git("rev-parse", "HEAD"),
        python=platform.python_version(),
        os=platform.platform(),
        provider=None,
        sessions=0,
        tokens=0,
        cached_tokens=0,
        input_sha256=hashlib.sha256(a.read_bytes() + b.read_bytes()).hexdigest(),
    )

    def call(key, *argv, code=0):
        then = monotonic()
        p = subprocess.run(
            [sys.executable, "-IB", cli, *argv],
            env=env,
            cwd=work,
            capture_output=True,
            text=True,
            timeout=120,
        )
        result[key] = round(monotonic() - then, 4)
        assert p.returncode == code, p.stderr
        return p.stdout.strip() + p.stderr.strip()

    def cpu():
        r = resource.getrusage(resource.RUSAGE_CHILDREN)
        return r.ru_utime + r.ru_stime

    start, before = monotonic(), cpu()
    result["version"] = call("startup_s", "--version")
    call(
        "import_s",
        "triage",
        "a.json",
        "b.json",
        "--effort",
        "deep",
        "--pause-after",
        "file",
    )
    (state,) = (work / ".git/repo-guard").glob("*/state.json")
    prior = state.read_bytes()
    assert json.loads(prior)["processed"] == 1
    call("cancel_command_s", "control", "latest", "cancel")
    assert (state.parent / "control").read_text().strip() == "cancel"
    raw = b.read_bytes()
    b.write_bytes(raw + b" ")
    assert "Input changed" in call("reject_s", "resume", "latest", code=2)
    assert state.read_bytes() == prior
    b.write_bytes(raw)
    call("resume_s", "resume", "latest")
    result.update(
        wall_s=round(monotonic() - start, 4),
        cpu_s=round(cpu() - before, 4),
        peak_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
    )
    folder = state.parent / "report"
    report = json.loads((folder / "report.json").read_bytes())
    data = report["rows"]
    assert data == [
        json.loads(line)
        for line in (folder / "findings.jsonl").read_text().splitlines()
    ]
    assert not report.get("panels") and len(data) == 400
    assert {r["rule"]: r["count"] for r in data} == {
        f"POLICY-{i}": 1 + int(150 <= i < 250) for i in range(400)
    }
    ids = {r["id"]: r["status"] for r in data}
    assert len(ids) == 400 and set(ids.values()) == {"needs-review"}
    assert all(r["location_check"] == "line-present" for r in data)
    sarif = json.loads((folder / "results.sarif").read_bytes())["runs"][0]["results"]
    assert len(sarif) == len(ids)
    assert {
        r["partialFingerprints"]["repoGuard/v1"]: r["properties"]["status"]
        for r in sarif
    } == ids
    table = [
        list(map(str.strip, line.split("|")))
        for line in (folder / "REPORT.md").read_text().splitlines()
        if line.startswith("| ")
    ]
    assert {
        line[1]: (line[6].replace(r"\-", "-"), int(line[7]))
        for line in table
        if line[1] in ids
    } == {r["id"]: (r["status"], r["count"]) for r in data}
    result.update(
        unique=len(ids), duplicates=sum(r["count"] - 1 for r in data), exports=4
    )
    print(json.dumps(result, indent=2))
    assert (
        result["wall_s"] < 120
        and result["startup_s"] < 3
        and result["peak_kib"] < 512 * 1024
    )


if __name__ == "__main__":
    if sys.platform != "linux" or not __debug__:
        raise SystemExit("Gunakan Python Linux tanpa -O")
    with tempfile.TemporaryDirectory() as temp:
        measure(Path(sys.argv[1]).resolve(), Path(temp) / "fixture")
