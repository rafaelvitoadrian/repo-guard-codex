"""Opt-in Python line tracing of isolated tests. Report only counts, never source."""

import json
import re
from pathlib import Path

from .inputs import local

TRACER = """
import sys,os,runpy,json
target=sys.argv[1]
destination=sys.argv[2]
sys.argv=sys.argv[3:]
observed=set()
root=os.getcwd()+os.sep
def visit(frame,event,arg):
    if event=="line" and frame.f_code.co_filename==target:
        observed.add(frame.f_lineno)
    return visit
sys.settrace(visit)
try:
    runpy.run_module(sys.argv[0],run_name="__main__",alter_sys=True)
finally:
    sys.settrace(None)
    with open(destination,"x") as out:
        json.dump(sorted(observed),out)
"""


def instrument(args, cwd, raw):
    if (
        len(args.argv) < 3
        or args.argv[1] != "-m"
        or not re.fullmatch(r"python(?:3(?:\.\d+)?)?", Path(args.argv[0]).name)
    ):
        raise ValueError("Tracing requires python3 -m MODULE ...")
    text = raw.decode()
    names = re.findall(r"^\+\+\+ b/([a-zA-Z0-9_./+-]+\.py)$", text, re.MULTILINE)
    if len(names) != 1 or text.count("\n+++ ") != 1:
        return args.argv, None
    name = names[0]
    additions = set()
    cursor = None
    for line in text.splitlines():
        header = re.match(r"^@@ -[0-9,]+ \+(\d+)(?:,\d+)? @@", line)
        if header:
            cursor = int(header[1])
        elif cursor is not None:
            if line.startswith("+"):
                additions.add(cursor)
            if line.startswith(("+", " ")):
                cursor += 1
    import secrets

    report = ".rg-lines-" + secrets.token_hex(8)
    root = "/work" if args.isolated else str(cwd)
    cmd = [args.argv[0], "-B", "-c", TRACER, root + "/" + name, report, *args.argv[2:]]
    return cmd, (cwd / report, additions)


def counts(meta):
    if not meta or not meta[0].exists():
        return {"status": "not measured"}
    observed = json.loads(local(meta[0]))
    if not isinstance(observed, list) or any(type(n) is not int for n in observed):
        raise ValueError("Invalid trace")
    visited = set(observed)
    added = len(meta[1])
    hits = len(visited & meta[1])
    return {"status": "measured", "added": added, "executed": hits}
