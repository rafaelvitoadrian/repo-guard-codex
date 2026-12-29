"""Read-only GitHub PR report checks with explicit opt-in polling."""

import json
import re
import subprocess
import time
from argparse import Namespace
from pathlib import Path

from .ci import ci
from .inputs import git


def refs(number):
    result = subprocess.check_output(
        [
            "gh",
            "api",
            "repos/{owner}/{repo}/pulls/" + str(number),
            "--jq",
            "[.base.sha, .head.sha, .state]",
        ]
    )
    base, head, state = json.loads(result)
    if not all(re.fullmatch("[0-9a-f]{40}", ref) for ref in (base, head)):
        raise ValueError("Expected GitHub commit IDs")
    return base, head, state


def ensure_local(rev):
    try:
        git("cat-file", "-e", rev + "^{commit}")
    except subprocess.CalledProcessError:
        subprocess.run(
            [
                "git",
                "fetch",
                "--no-tags",
                "--no-write-fetch-head",
                "--no-recurse-submodules",
                "origin",
                rev,
            ],
            check=True,
        )


def review_pr(args):
    if args.number < 1 or args.checks < 1:
        raise ValueError("Use a positive PR number and check count")
    last = None
    status = 0
    for step in range(args.checks):
        if step:
            time.sleep(60)
        base, head, state = refs(args.number)
        if (base, head) != last:
            ensure_local(base)
            ensure_local(head)
            out = (
                Path(args.output) / f"pr-{args.number}" / (base[:12] + "-" + head[:12])
            )
            print(f"PR #{args.number} · {out}", flush=True)
            status = ci(Namespace(**dict(vars(args), base=base, head=head, output=out)))
            last = (base, head)
        else:
            print("Revisi PR tetap.", flush=True)
        if state != "open":
            break
    return status
