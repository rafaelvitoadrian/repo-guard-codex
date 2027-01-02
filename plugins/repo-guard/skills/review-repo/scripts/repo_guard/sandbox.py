"""Linux isolation for review sessions and disposable test worktrees."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from threading import Timer


def require_linux():
    if sys.platform != "linux":
        raise ValueError("Isolasi bubblewrap dan sealed memerlukan Linux. Tidak ada fallback.")


def sandbox(work=None):
    require_linux()
    exe = shutil.which("bwrap", path="/usr/bin:/bin")
    if not exe:
        raise ValueError("Install bubblewrap. No unsandboxed fallback.")
    cmd = [
        exe,
        "--unshare-all",
        "--die-with-parent",
        "--new-session",
        "--clearenv",
        "--cap-drop",
        "ALL",
        "--setenv",
        "PATH",
        "/usr/bin:/bin",
        "--setenv",
        "HOME",
        "/tmp",
        "--setenv",
        "LC_ALL",
        "C.UTF-8",
        "--ro-bind",
        "/usr",
        "/usr",
        "--symlink",
        "usr/bin",
        "/bin",
        "--symlink",
        "usr/lib",
        "/lib",
        "--symlink",
        "usr/lib64",
        "/lib64",
        "--dev",
        "/dev",
        "--proc",
        "/proc",
        "--tmpfs",
        "/tmp",
    ]
    if work:
        return cmd + ["--bind", str(work), "/work", "--chdir", "/work"]
    return cmd + [
        "--ro-bind",
        str(Path(__file__).resolve().parent),
        "/app/repo_guard",
        "--chdir",
        "/tmp",
    ]


def check():
    code = """import os,sys
assert 'RG_CANARY' not in os.environ
assert not os.path.exists(sys.argv[1]) and not os.path.exists('/work')
for i,ns in enumerate(['net','pid','mnt']):
    assert os.readlink('/proc/self/ns/'+ns)!=sys.argv[2+i]
assert os.statvfs('/app/repo_guard').f_flag & os.ST_RDONLY
"""
    with tempfile.NamedTemporaryFile() as f:
        cmd = sandbox() + ["/usr/bin/python3", "-ISB", "-c", code, f.name]
        cmd.extend(os.readlink("/proc/self/ns/" + n) for n in ("net", "pid", "mnt"))
        subprocess.run(cmd, env={"RG_CANARY": "1"}, timeout=10, check=True)
    print(
        "PASS sandbox: private network, PID, mounts, environment and read-only worker"
    )


def review(args, role, kind, data, notify):
    """Run prompt creation and decision handling inside a single isolated worker.

    Only one model exchange can cross the stdio boundary. The parent owns credentials,
    endpoint and model configuration, and never runs programs named by the worker.
    """
    from . import broker

    cmd = sandbox() + [
        "/usr/bin/python3",
        "-ISB",
        "-c",
        "import sys;sys.path.insert(0,'/app');from repo_guard.sandbox import child;child()",
    ]
    job = {
        "role": role,
        "reasoning": getattr(args, "reasoning", None),
        "kind": kind,
        "data": data,
        "provider": args.provider,
        "model": args.model,
        "max_output": args.max_output,
        "fast": getattr(args, "fast", False),
        "openrouter": broker.is_openrouter(args),
        "timeout": args.timeout,
    }
    notify("isolating")
    with subprocess.Popen(
        cmd,
        env={},
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as proc:
        timer = Timer(args.timeout + 45, proc.kill)
        timer.start()
        try:
            proc.stdin.write(json.dumps(job).encode() + b"\n")
            proc.stdin.flush()
            body = json.loads(proc.stdout.readline(512000))
            notify("reviewing")
            raw = broker.exchange(args.provider, args.model, body, args.timeout)
            notify("validating")
            proc.stdin.write(json.dumps(raw).encode() + b"\n")
            proc.stdin.close()
            vote = json.loads(proc.stdout.readline(32000))
            if proc.wait(timeout=5) != 0 or vote["actor"] != role:
                raise ValueError("Isolated review failed")
            return vote
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()


def child():
    import sys
    from argparse import Namespace

    from . import broker, panel

    data = json.loads(sys.stdin.readline())

    def relay(provider, model, body, timeout):
        print(json.dumps(body), flush=True)
        return json.loads(sys.stdin.readline())

    broker.exchange = relay
    args = Namespace(**data, isolated=False)
    result = panel.worker(args.role, args.kind, args.data, args, lambda _: None)
    print(json.dumps(result), flush=True)
