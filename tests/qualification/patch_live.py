"""CSP-17. Uji patch T1 pada salinan sementara. Bawaan tanpa koneksi penyedia."""

import argparse
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[1] / "plugins/repo-guard/skills/review-repo/scripts"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(SCRIPTS))

from codex_access import check as check_access
from observe import REPORT, REVISION, collect
from prepare import prepare
from repo_guard import __version__, broker, patches, runs, sandbox
from repo_guard.inputs import digest, local


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def begin_stage(result, stage):
    # Jangan tampilkan saldo tahap sebelumnya sebagai total bila proses terputus.
    result.update(
        stage=stage, sessions=None, tokens=None, cached_input_tokens=None,
        cost_usd=None, independent=None, failed_records=None,
        cancelled_records=None, failure_categories=None,
    )


def metrics(run, result):
    records = [v for p in run["panels"] for v in p["votes"]]
    records.extend(run.get("attempts", []))
    tokens = [broker.token_count(v) for v in records]
    cached = [(v.get("usage") or {}).get("cached_input_tokens") for v in records]
    sessions = [v["session"] for v in records if v.get("session")]
    result.update(
        sessions=len(sessions),
        failed_records=sum(v.get("state") == "failed" for v in records),
        cancelled_records=sum(v.get("state") == "cancelled" for v in records),
        failure_categories=sorted({
            v.get("provider_error") if v.get("provider_error") in (
                "auth", "access", "quota", "temporary", "budget", "request", "timeout"
            ) else "unknown"
            for v in records if v.get("state") == "failed"
        }),
        independent=bool(records) and len(set(sessions)) == len(records),
        tokens=sum(tokens) if tokens and None not in tokens else None,
        cached_input_tokens=sum(cached) if cached and None not in cached else None,
        cost_usd=None,
        panels=[
            {
                "stage": p["kind"],
                "result": p.get("result"),
                "seconds": round(p["finished"] - p["started"], 3)
                if p.get("finished") is not None and p.get("started") is not None
                else None,
            }
            for p in run["panels"]
        ],
    )


def exercise(args, temp, result):
    for key in list(os.environ):
        if key.startswith(("GIT_", "GITHUB_")):
            del os.environ[key]
    target = temp / "t1"
    require(
        prepare(target) == {"revision": REVISION, "input_sha256": REPORT},
        "Input T1 berbeda dari acuan",
    )
    os.chdir(target)
    os.environ["GIT_OPTIONAL_LOCKS"] = "0"
    os.environ.pop("REPO_GUARD_HOME", None)
    sandbox.check()
    if args.live:
        result.update(stage="access", sessions=0, access="unknown")
        for key in ("OPENAI_API_KEY", "CODEX_API_KEY"):
            os.environ.pop(key, None)
        version = subprocess.check_output(["codex", "--version"], timeout=15, text=True).strip()
        require(re.fullmatch(r"codex-cli [0-9][0-9.a-zA-Z+-]{0,64}", version), "Versi CLI")
        result["cli"] = version
        subprocess.run(
            ["codex", "login", "status"], check=True, timeout=15,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        result["access"] = check_access()
        require(result["access"] == "ready", "Akses Codex belum terverifikasi")
    else:
        sys.path.insert(0, str(HERE.parent))
        from test_v6 import REVIEWER

        fake = temp / "codex"
        fake.write_text(REVIEWER)
        fake.chmod(0o700)
        # The temporary path has no other Codex binary, even if the system is logged in.
        for name, path in (("python3", sys.executable), ("git", shutil.which("git"))):
            (temp / name).symlink_to(path)
        os.environ.clear()
        os.environ.update(PATH=str(temp), HOME=str(temp), GIT_OPTIONAL_LOCKS="0")
        require(shutil.which("codex") == str(fake), "Simulasi tidak tersedia")
        if args.simulate_rejection:
            (temp / "once").touch()

    def original():
        return {
            name: digest(local(name))
            for name in (".git/index", "sample.py", "test_policy.py",
                         "POLICY.md", "reports/retention.sarif")
        }

    baseline = original()

    def invoke(*command):
        return subprocess.run(
            [sys.executable, "-IB", str(SCRIPTS / "guard.py"), *command],
            check=False, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=1500,
        ).returncode

    common = ["--agents", "1", "--rounds", "1", "--budget", str(args.budget),
              "--provider", "codex", "--send"]
    start = time.monotonic()
    begin_stage(result, "triage")
    code = invoke("triage", "reports/retention.sarif", "--source", "--doc",
                  "POLICY.md", *common)
    result["triage_exit"] = code
    result["triage_seconds"] = round(time.monotonic() - start, 3)
    folder = runs.folder("latest")
    run = runs.read("latest")
    metrics(run, result)
    summary = collect(folder / "report", "live" if args.live else "simulated")
    result["triage_model"] = summary["model"]
    result["export_consistent"] = summary["cases"][0]["export_consistent"]
    require(
        code == 0 and summary["cases"][0]["status"] == "verified"
        and summary["cases"][0]["export_consistent"] and result["independent"]
        and result["sessions"] == 3 and result["tokens"] is not None
        and result["tokens"] < args.budget,
        "Triase belum lengkap atau kuota tidak cukup",
    )
    start = time.monotonic()
    result.update(triage_sessions=result["sessions"], triage_tokens=result["tokens"])
    begin_stage(result, "draft")
    code = invoke(
        "draft", "latest", "--evidence", "POLICY.md", "--verify-patches",
        "--test-json", '["python3","-m","unittest","test_policy"]',
        "--max-output", "4096", *common,
    )
    result["draft_exit"] = code
    result["draft_seconds"] = round(time.monotonic() - start, 3)
    run = runs.read("latest")
    metrics(run, result)
    result["original_preserved"] = original() == baseline
    require(result["original_preserved"], "Berkas atau indeks berubah")
    require(
        result["independent"] and result["tokens"] is not None
        and result["tokens"] <= args.budget,
        "Sesi tidak independen, token tidak diketahui atau anggaran terlampaui",
    )
    bundle = folder / "patches"
    if code != 0:
        require(not run.get("patch") and not bundle.exists(), "Patch tanpa izin")
        result["withheld"] = True
        require(
            args.simulate_rejection and code == 3
            and run["panels"][-1]["result"] == "reject",
            "Tidak ada patch yang disetujui",
        )
        return

    require(not args.simulate_rejection, "Patch tertolak diterbitkan")
    require(
        result["sessions"] == 10 and len(run["attempts"]) == 1
        and [p["result"] for p in run["panels"]] == ["verified", "approve", "approve"]
        and run["panels"][-1]["target"] == "patch"
        and run["panels"][-2]["target"] == "patch:" + run["rows"][0]["id"],
        "Tahap persetujuan tidak lengkap",
    )
    result["stage"] = "integrity"
    runs.require_approval(run)
    require(runs.bundle_files(bundle) == run["patch"]["files"], "Digest patch berbeda")
    result["regressions"] = [
        [p["test"]["before"], p["test"]["after"]] for p in run["panels"][1:]
    ]
    require(result["regressions"] == [[1, 0], [1, 0]], "Regresi T1 tidak terbukti")
    patches.check(bundle, REVISION)
    result["patch_sha256"] = run["patch"]["files"]["ALL_SECURITY_FIXES.patch"]
    result["rollback"] = True
    # Prove that the same approval cannot authorize different bytes.
    with (bundle / "ALL_SECURITY_FIXES.patch").open("ab") as patch:
        patch.write(b"\n")
    require(invoke("check-worktree", "latest") == 2, "Perubahan patch tidak terdeteksi")
    result["tamper_detected"] = True
    require(original() == baseline, "Indeks atau sumber berubah saat rollback")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Berkas JSON baru")
    cases = parser.add_mutually_exclusive_group()
    cases.add_argument("--live", action="store_true")
    cases.add_argument("--simulate-rejection", action="store_true")
    parser.add_argument("--approve-sessions", type=int)
    parser.add_argument("--budget", type=int)
    args = parser.parse_args()
    if args.live:
        if args.approve_sessions != 10 or not args.budget or not 0 < args.budget <= 250000:
            parser.error("Perlu izin untuk 10 sesi dan anggaran eksplisit hingga 250000")
    else:
        args.budget = 250000
    result = {
        "mode": "REAL" if args.live else "SIMULATED",
        "version": __version__, "revision": REVISION, "input_sha256": REPORT,
        "provider": "codex", "budget": args.budget, "passed": False,
        "scenario": "rejection" if args.simulate_rejection else "approval",
    }
    cwd = Path.cwd()
    source = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=HERE, text=True, stderr=subprocess.DEVNULL,
        env={"PATH": os.environ["PATH"]},
    ).strip()
    result["source"] = source
    if args.live and subprocess.check_output(
        ["git", "status", "--porcelain"], cwd=HERE, env={"PATH": os.environ["PATH"]}
    ):
        parser.error("Gunakan checkout Git bersih untuk bukti model nyata")
    with args.output.open("x", encoding="utf-8") as out:
        start = time.monotonic()
        try:
            with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(sys.stderr):
                try:
                    exercise(args, Path(folder), result)
                finally:
                    os.chdir(cwd)
            result.update(passed=True, stage="complete")
        except (ValueError, TypeError, KeyError, OSError, IndexError, subprocess.SubprocessError):
            print("Validasi T1 dihentikan. Periksa tahap terakhir di JSON.", file=sys.stderr)
        finally:
            result["duration_seconds"] = round(time.monotonic() - start, 3)
            json.dump(result, out, indent=2)
            out.write("\n")
    return 0 if result["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
