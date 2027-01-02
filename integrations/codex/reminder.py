"""Pengingat PostToolUse lokal. Jangan jalankan atau rekam teks perintah."""

import json
import os
import re
import shlex
import subprocess
import sys
from argparse import Namespace
from pathlib import Path

sys.path.insert(
    0,
    str(
        Path(__file__).resolve().parents[2]
        / "plugins/repo-guard/skills/review-repo/scripts"
    ),
)

from repo_guard.delivery import mark_reminder
from repo_guard.inputs import commit, git
from repo_guard.lifecycle import preferences

LIMIT = 256 * 1024


def successful_output(response):
    if isinstance(response, dict):
        if type(response.get("exit_code")) is int and response["exit_code"] == 0:
            return response.get("output", "")
    elif isinstance(response, str):
        # PostToolUse can also fire after a nonzero exit.
        match = re.search(
            r"(?m)^(?:Process exited with code |Exit code: )(-?\d+)\s*$", response
        )
        if match and match[1] == "0":
            return response
    return ""


def event(payload):
    if (
        payload.get("hook_event_name") != "PostToolUse"
        or payload.get("tool_name") != "Bash"
    ):
        return
    raw = payload["tool_input"]["command"]
    if not isinstance(raw, str) or not raw.lstrip().startswith(
        ("git push", "gh pr create")
    ):
        return
    if any(c in raw for c in "\n\r;&|`$<>"):
        return
    args = shlex.split(raw)
    output = successful_output(payload.get("tool_response"))
    if not isinstance(output, str) or not output:
        return
    if args[:2] == ["git", "push"]:
        branch = git("symbolic-ref", "--quiet", "--short", "HEAD").decode().strip()
        rest = args[2:]
        if rest and rest[0] in ("--set-upstream", "-u"):
            rest = rest[1:]
        if rest not in ([], ["origin"], ["origin", branch], ["origin", "HEAD"]):
            return
        if re.search(r"(?m)^ *\S.* -> " + re.escape(branch) + r"\s*$", output):
            return "push"
    if args[:3] == ["gh", "pr", "create"]:
        if any(
            a.startswith(("--dry-run", "--head", "--repo", "-H", "-R", "--web"))
            for a in args[3:]
        ):
            return
        if re.search(
            r"(?m)^https://github\.com/[\w.-]+/[\w.-]+/pull/[1-9]\d*\s*$", output
        ):
            return "pr"


def handle():
    if os.getenv("REPO_GUARD_REMIND", "on").lower() in ("off", "0", "false"):
        return {}
    if not preferences(Namespace(command="remind")):
        return {}
    raw = sys.stdin.buffer.read(LIMIT + 1)
    if len(raw) > LIMIT:
        return {}
    payload = json.loads(raw)
    if Path(payload["cwd"]).resolve() != Path.cwd():
        return {}
    kind = event(payload)
    if kind and mark_reminder(commit("HEAD")):
        return {
            "systemMessage": f"Repo Guard · {kind} · Periksa laporan sebelum merge."
        }
    return {}


if __name__ == "__main__":
    try:
        print(json.dumps(handle()))
    except (
        KeyError,
        ValueError,
        TypeError,
        RecursionError,
        AttributeError,
        RuntimeError,
        subprocess.SubprocessError,
        OSError,
    ):
        print(
            json.dumps(
                {
                    "systemMessage": "Repo Guard · Pengingat tidak tersedia. Periksa konfigurasi lokal."
                }
            )
        )
