"""Pemeriksaan akun ChatGPT untuk T1. Tidak membuka thread atau meminta inferensi."""

import json
import os
import re
import subprocess
import tempfile
from threading import Timer


def classify(reply):
    if not isinstance(reply, dict):
        return "unknown"
    if "error" in reply:
        error = reply["error"]
        message = error.get("message") if isinstance(error, dict) else None
        status = re.search(
            r"\b(?:HTTP(?:/\d(?:\.\d)?)?|status(?: code)?)[: ]+(\d{3})\b",
            message if isinstance(message, str) else "",
            re.IGNORECASE,
        )
        if status:
            return {"401": "auth", "403": "access", "429": "quota"}.get(
                status[1], "unknown"
            )
        return "unknown"
    result = reply.get("result")
    if not isinstance(result, dict):
        return "unknown"
    allowed = result.get("ordinaryUsageAllowed")
    if allowed is not True:
        return "access" if allowed is False else "unknown"
    buckets = result.get("rateLimitsByLimitId")
    if buckets is not None and not isinstance(buckets, dict):
        return "unknown"
    snapshots = [result.get("rateLimits")]
    if buckets and "codex" in buckets:
        snapshots.append(buckets["codex"])
    for snapshot in snapshots:
        status = check_snapshot(snapshot)
        if status != "ready":
            return status
    return "ready"


def check_snapshot(limits):
    if not isinstance(limits, dict):
        return "unknown"
    spend = limits.get("spendControlReached")
    if spend is not None and type(spend) is not bool:
        return "unknown"
    if spend or limits.get("rateLimitReachedType") is not None:
        return "quota"
    individual = limits.get("individualLimit")
    if individual is not None:
        remaining = (
            individual.get("remainingPercent") if isinstance(individual, dict) else None
        )
        if type(remaining) is not int or not 0 <= remaining <= 100:
            return "unknown"
        if remaining == 0:
            return "quota"
    for key in ("primary", "secondary"):
        window = limits.get(key)
        if window is None:
            continue
        used = window.get("usedPercent") if isinstance(window, dict) else None
        if type(used) is not int or not 0 <= used <= 100:
            return "unknown"
        if used == 100:
            return "quota"
    return "ready"


def check():
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        in {
            "PATH",
            "HOME",
            "USER",
            "LANG",
            "SYSTEMROOT",
            "USERPROFILE",
            "APPDATA",
            "LOCALAPPDATA",
            "CODEX_HOME",
            "HTTPS_PROXY",
            "HTTP_PROXY",
            "NO_PROXY",
            "SSL_CERT_FILE",
        }
    }
    with (
        tempfile.TemporaryDirectory() as tmp,
        subprocess.Popen(
            ["codex", "app-server"],
            cwd=tmp,
            env=env,
            text=True,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        ) as proc,
    ):

        def rpc(seq, method, params):
            print(
                json.dumps({"id": seq, "method": method, "params": params}),
                file=proc.stdin,
                flush=True,
            )
            for line in proc.stdout:
                reply = json.loads(line)
                if isinstance(reply, dict) and reply.get("id") == seq:
                    return reply
            return {}

        timer = Timer(20, proc.kill)
        timer.start()
        try:
            reply = rpc(
                1, "initialize", {"clientInfo": {"name": "guard_qa", "version": "1.0"}}
            )
            if "error" in reply or "result" not in reply:
                return "unknown"
            print('{"method":"initialized"}', file=proc.stdin, flush=True)
            return classify(
                rpc(2, "account/rateLimits/read", {"excludeResetCreditDetails": True})
            )
        except (ValueError, OSError):
            return "unknown"
        finally:
            timer.cancel()
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    status = check()
    print(status)
    raise SystemExit(0 if status == "ready" else 2)
