"""CSP-23. Benchmark antrean sungguhan dengan worker sintetis tanpa jaringan."""

import contextlib
import io
import json
import os
import platform
import resource
import subprocess
import sys
import tempfile
from pathlib import Path
from threading import Barrier, Lock
from time import monotonic, process_time, sleep
from unittest.mock import patch


def benchmark(root):
    sys.path.insert(0, str(root / "plugins/repo-guard/skills/review-repo/scripts"))
    from repo_guard import __version__, broker, cli, lifecycle, panel, runs
    from repo_guard.reports import write

    def git(*args):
        return subprocess.check_output(["git", *args], text=True).strip()

    def check(truth, reason):
        if not truth:
            raise ValueError(reason)

    version = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=root, text=True
    ).strip()
    os.environ.clear()
    os.environ.update(
        PATH="/usr/bin:/bin",
        GIT_CONFIG_NOSYSTEM="1",
        HOME=os.getcwd(),
        GIT_AUTHOR_DATE="2025-01-01T00:00:00Z",
        GIT_COMMITTER_DATE="2025-01-01T00:00:00Z",
    )
    git("init", "-q", "-b", "bench", "--object-format=sha1")
    Path("sample.txt").write_bytes(b"sample\n")
    data = [
        {"rule": f"T-{i:03}", "line": 1, "path": "sample.txt", "severity": "low"}
        for i in range(200)
    ]
    Path("reports.json").write_text(json.dumps(data + data[:50]))
    git("add", ".")
    git(
        "-c",
        "user.name=Demo",
        "-c",
        "user.email=demo@example.org",
        "commit",
        "-qm",
        "T",
    )
    start, cpu = monotonic(), process_time()
    result = {
        "source": version,
        "plugin": __version__,
        "revision": git("rev-parse", "HEAD"),
        "mode": "SIMULATED",
        "python": platform.python_version(),
        "os": platform.platform(),
    }
    with contextlib.redirect_stdout(io.StringIO()):
        runs.start(["reports.json"], git("rev-parse", "HEAD"), None, "deep")
    rows = runs.read("latest")["rows"]
    check(len(rows) == 200 and sum(r["count"] for r in rows) == 250, "Impor hilang")
    for group in (0, 1):
        folder = Path(str(group))
        folder.mkdir()
        for row in rows[group * 100 : (group + 1) * 100]:
            (folder / (row["id"] + ".txt")).write_text("Synthetic case")
    failed_key = (rows[100]["rule"], "independent-verifier")
    successful = set()
    starts = []
    lock = Lock()
    active = peak = calls = 0
    cancelled = stopped = 0.0
    ctl = runs.folder("latest") / "control"

    def cancel():
        nonlocal cancelled
        write(ctl, "cancel")
        cancelled = monotonic()

    ready = Barrier(4, action=cancel, timeout=10)

    def answer(rule):
        return "unsupported" if int(rule.split("-")[1]) % 2 else "verified"

    def worker(role, kind, packet, args, notify):
        nonlocal active, calls, peak, stopped
        key = (packet["rule"], role)
        with lock:
            starts.append(monotonic())
            active += 1
            peak = max(peak, active)
            calls += 1
            first = calls <= 4
            if key in successful:
                raise AssertionError("Suara sukses dieksekusi dua kali")
        if first:
            ready.wait()
        notify("reviewing")
        sleep(0.01)
        with lock:
            active -= 1
            if first:
                stopped = monotonic()
            if key == failed_key and "failed" not in result:
                result["failed"] = 1
                return {
                    "actor": role,
                    "state": "failed",
                    "verdict": "needs-review",
                    "evidence": "No response",
                    "usage": None,
                }
            successful.add(key)
            return {
                "actor": role,
                "state": "done",
                "session": ".".join(key),
                "verdict": answer(key[0]),
                "evidence": "Synthetic result",
                "severity": "low",
                "usage": {
                    "input_tokens": 12,
                    "cached_input_tokens": 5,
                    "output_tokens": 3,
                },
            }

    def batch(group, expected, label, resume=False):
        t = monotonic()
        starts.clear()
        options = [
            "batch",
            "latest",
            "--evidence-dir",
            str(group),
            "--agents",
            "4",
            "--rounds",
            "1",
            "--send",
        ]
        if resume:
            options.append("--resume-agents")
            write(ctl, "resume")
        args = cli.parser().parse_args(options)
        with runs.writer("latest"):
            code = panel.batch(args)
        result[label] = round(monotonic() - t, 4)
        result[label[:-2] + "_queue"] = {
            "first_s": round(min(starts) - t, 4),
            "last_s": round(max(starts) - t, 4),
            "calls": len(starts),
        }
        check(code == expected, f"Kode {code} pada {label}")

    with (
        patch.object(panel, "worker", worker),
        patch.object(
            panel, "events", side_effect=AssertionError("Codex tidak diizinkan")
        ),
        patch.object(
            broker, "exchange", side_effect=AssertionError("API tidak diizinkan")
        ),
        contextlib.redirect_stdout(io.StringIO()),
    ):
        batch(0, 130, "cancel_batch_s")
        result.update(
            stop_s=round(stopped - cancelled, 4),
            cancel_checkpoint_s=round(monotonic() - cancelled, 4),
        )
        check(calls == 4 and active == 0 and peak == 4, "Batas antrean")
        check(
            result["stop_s"] < 1.5 and result["cancel_checkpoint_s"] < 8, "Lambat batal"
        )
        check(
            all(r["status"] == "needs-review" for r in runs.read("latest")["rows"]),
            "Konfirmasi dini",
        )
        batch(0, 0, "resume_s", True)
        check(calls == 300, "Sesi diulang saat resume")
        batch(1, 2, "partial_s")
        partial = runs.read("latest")
        check(
            [r["rule"] for r in partial["rows"] if r["status"] == "needs-review"]
            == [failed_key[0]],
            "Kegagalan tidak terisolasi",
        )
        batch(1, 0, "recover_s", True)
    run = runs.read("latest")
    votes = run["panels"][-1]["votes"]
    check(
        panel.vote_result("finding", [votes[0], votes[0], votes[2]]) == "needs-review",
        "Sesi ganda diterima",
    )
    expected = {r["id"]: answer(r["rule"]) for r in rows}
    folder = runs.folder("latest") / "report"
    report = json.loads((folder / "report.json").read_bytes())
    lines = [
        json.loads(line)
        for line in (folder / "findings.jsonl").read_text().splitlines()
    ]
    check(
        report["rows"] == lines
        and len(lines) == 200
        and {r["id"]: r["status"] for r in lines} == expected,
        "JSON atau JSONL berbeda",
    )
    sarif = json.loads((folder / "results.sarif").read_bytes())["runs"][0]["results"]
    check(
        len(sarif) == 200
        and {
            r["partialFingerprints"]["repoGuard/v1"]: r["properties"]["status"]
            for r in sarif
        }
        == expected,
        "SARIF berbeda",
    )
    table = [
        [s.strip() for s in line.split("|")]
        for line in (folder / "REPORT.md").read_text().splitlines()
        if line.startswith("| ")
    ]
    check(
        {r[1]: r[6].replace(r"\-", "-") for r in table if r[1] in expected} == expected,
        "Markdown berbeda",
    )
    usage = lifecycle.stats(run)
    result.update(
        sessions=len(successful),
        calls=calls,
        peak=peak,
        synthetic_tokens=usage["known_tokens"],
        synthetic_cached=usage["known_cached_tokens"],
        simulated_usd=usage["actual_usd"],
        verified=sum(r["status"] == "verified" for r in lines),
        unsupported=sum(r["status"] == "unsupported" for r in lines),
        wall_s=round(monotonic() - start, 4),
        cpu_s=round(process_time() - cpu, 4),
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )
    check(len(successful) == 600 and calls == 601 and peak == 4, "Sesi tidak sesuai")
    check(
        result["synthetic_tokens"] == 9000 and result["synthetic_cached"] == 3000,
        "Token ganda",
    )
    check(result["verified"] == result["unsupported"] == 100, "Hasil berbeda")
    check(
        result["wall_s"] < 180 and result["peak_kib"] < 512 * 1024, "Batas sumber daya"
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    if sys.platform != "linux" or len(sys.argv) != 2:
        raise SystemExit("Gunakan Python Linux dan berikan root checkout")
    checkout = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as work:
        os.chdir(work)
        benchmark(checkout)
