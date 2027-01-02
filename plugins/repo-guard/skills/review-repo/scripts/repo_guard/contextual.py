"""Evidence on demand. Only explicit Git paths and the original location are eligible."""

import json
import re

from .inputs import blob, digest, local, safe_path, tree
from .metadata import redact
from .provenance import audit


def prepare(args, run, row, data):
    from .evidence import supplement

    names = getattr(args, "read", [])
    excerpts = getattr(args, "excerpt", [])
    if len(names) + len(excerpts) > 32:
        raise ValueError(
            "Select up to 32 files or ranges. Preview must fit 48000 JSON characters"
        )
    files = tree(run["rev"]) if names or excerpts else {}
    extra = {}
    for spec in excerpts:
        match = re.fullmatch(r"(.+):([1-9][0-9]*)-([1-9][0-9]*)", spec)
        if not match:
            raise ValueError("Use --excerpt FILE:START-END")
        name = safe_path(match[1])
        start, end = int(match[2]), int(match[3])
        if (
            name not in files
            or files[name][1] > 2**21
            or not 0 <= end - start < 200
            or re.search(r"(?i)(^|/)(\.env.*|id_rsa|.*\.(key|pem|pfx|p12))$", name)
        ):
            raise ValueError(
                "Select up to 200 lines in a tracked text file under 2 MiB"
            )
        content = blob(files[name]).decode()
        lines = content.splitlines()
        if end > len(lines) or "\0" in content:
            raise ValueError("Unavailable line range")
        text = "\n".join(lines[start - 1 : end])
        audit(run, name, text, start)
        extra[spec] = redact(text)
    for value in names:
        name = safe_path(value)
        if (
            name not in files
            or files[name][1] > 16384
            or re.search(r"(?i)(^|/)(\.env.*|id_rsa|.*\.(key|pem|pfx|p12))$", name)
        ):
            raise ValueError("Select small tracked text files without credentials")
        text = blob(files[name]).decode()
        if "\0" in text:
            raise ValueError("Binary evidence")
        audit(run, name, text)
        extra[name] = redact(text)
    if extra:
        data["related"] = extra
    if getattr(args, "expand", False) and "source" in data:
        wider = supplement(run, row, True, min(100, max(30, args.radius * 3)))["source"]
        if wider != data["source"]:
            data["extended"] = wider
            audit(run, wider["path"], wider["text"], wider["start"])


def review(role, kind, data, args, notify):
    from .panel import worker

    if hasattr(args, "admission"):
        from .model_policy import review as worker

    if "extended" not in data and "related" not in data:
        return worker(role, kind, data, args, notify)
    from copy import copy
    from time import monotonic

    initial = {k: v for k, v in data.items() if k not in ("related", "extended")}
    visible = {}
    choices = data.get("related", {})
    deadline = monotonic() + getattr(args, "timeout", 180)
    sessions = []
    responses = []
    usage = {}
    rounds = getattr(args, "rounds", 2)
    widened = False
    for i in range(rounds):
        context = dict(initial)
        if i:
            context["related"] = dict(visible)
        if widened:
            context["source"] = data["extended"]
        remaining = [name for name in choices if name not in visible]
        if i + 1 < rounds and remaining:
            context.update(
                available_evidence=remaining,
                review_protocol="If necessary vote needs-review and write READ <exact listed name> as evidence to request one more file or excerpt.",
            )
        if len(json.dumps(context)) > 48000:
            raise ValueError("Reduce evidence selection")
        current = copy(args)
        if current is not None:
            current.timeout = max(1, int(deadline - monotonic()))
        answer = worker(role, kind, context, current, notify)
        if answer["state"] == "cancelled":
            # Putaran yang belum dikirim tidak menghapus tagihan putaran sebelumnya.
            if not responses:
                return dict(answer, rounds=0, session_ids=[], first_session=None)
            answer["state"] = "failed"
            break
        responses.append(answer)
        sessions.append(answer.get("session"))
        if usage is not None and answer.get("usage"):
            for k, v in answer["usage"].items():
                usage[k] = usage.get(k, 0) + v
        else:
            usage = None
        if (
            answer["state"] != "done"
            or answer["verdict"] != "needs-review"
            or i + 1 == rounds
            or monotonic() >= deadline
        ):
            break
        request = answer["evidence"].removeprefix("READ ").strip()
        if answer["evidence"].startswith("READ ") and request in remaining:
            visible[request] = choices[request]
        elif "extended" not in data or widened:
            break
        widened = "extended" in data
        notify("expanded evidence")
    if answer["state"] == "done" and (
        not all(sessions) or len(set(sessions)) != len(sessions)
    ):
        answer.update(
            state="failed",
            verdict="needs-review",
            evidence="Independent session unavailable",
        )
    if hasattr(args, "admission"):
        from .model_policy import total

        answer.update(
            requests=[a for v in responses for a in v["requests"]],
            actual_usd=total(responses, "actual_usd"),
            unconfirmed_reservation=sum(
                v["unconfirmed_reservation"] for v in responses
            ),
            unconfirmed_usd=sum(v.get("unconfirmed_usd", 0) for v in responses),
        )
    answer.update(
        rounds=len(sessions),
        session_ids=sessions,
        first_session=sessions[0],
        usage=usage,
        extra_files=list(context.get("related", {})),
        expanded_source=widened,
    )
    return answer


def declarations(args, run):
    paths = getattr(args, "deployment", [])
    exports = getattr(args, "connector_export", [])
    github = getattr(args, "github_facts", [])
    if getattr(args, "approved_deployment", False):
        from .sources import approved
        return approved(run, tree(run["rev"]))
    if not paths and not exports and not github:
        return []
    index = tree(run["rev"])
    if "auto" in paths:
        paths = [k for k in paths if k != "auto"] + [
            k
            for k in index
            if k in ("deployment.json", "deploy.json")
            or k.startswith("deploy/")
            and k.endswith(".json")
        ]
    if len(paths) + len(exports) + len(github) > 12:
        raise ValueError("Limit deployment sources to 12")
    result = []
    for name in paths:
        key = safe_path(name)
        if key not in index or index[key][1] > 65536:
            raise ValueError("Invalid deployment source")
        result.extend(facts(blob(index[key]), key, index[key][0], "git", run))
    for spec in github:
        import subprocess
        from urllib.parse import quote

        m = re.fullmatch(
            r"([a-zA-Z0-9-]+)/([a-zA-Z0-9_.-]+)@([0-9a-f]{40}):(.+\.json)", spec
        )
        if not m or m[2] in (".", "..") or redact(spec) != spec:
            raise ValueError("Specify read-only facts as OWNER/REPO@FULL_SHA:path.json")
        file = quote(safe_path(m[4]), safe="/")
        url = f"repos/{m[1]}/{m[2]}/contents/{file}?ref={m[3]}"
        raw = subprocess.check_output(
            [
                "gh",
                "api",
                "--hostname",
                "github.com",
                "-H",
                "Accept: application/vnd.github.raw+json",
                url,
            ],
            timeout=30,
        )
        result.extend(facts(raw, spec, None, "connector", run))
    for n, name in enumerate(exports):
        result.extend(facts(local(name), f"connector-{n + 1}", None, "connector", run))
    return result


def facts(raw, path, oid, kind, run):
    if len(raw) > 65536:
        raise ValueError("Deployment JSON too large")
    doc = json.loads(raw)
    if not isinstance(doc, dict):
        raise TypeError("Expected JSON object")
    owner = doc.get("owner", kind)
    if not isinstance(owner, str) or not owner.isprintable() or redact(owner) != owner:
        raise ValueError("Invalid owner")
    keys = {
        key
        for group in run.get("context", {}).get("requires", {}).values()
        for key in group
    }
    keys.update(run.get("declared_keys", []))
    # Only a selected Git declaration can attest coverage of all declared routes.
    if doc.get("environment") and doc["environment"] != run.get("context", {}).get(
        "environment"
    ):
        raise ValueError("Deployment environment differs from context")
    from .inputs import clean

    meta = {
        k: clean(doc[k])
        for k in ("reference", "observed_at", "environment")
        if k in doc
    }
    if redact(meta) != meta:
        raise ValueError("Unsafe citation")
    out = []

    def visit(obj, prefix):
        if not isinstance(obj, dict):
            return
        for k, v in obj.items():
            key = prefix + k
            if isinstance(v, dict):
                visit(v, key + ".")
            if key not in keys or type(v) not in (str, int, bool):
                continue
            if redact({key: v}) != {key: v} or re.search(
                "(?i)secret|password|token|api.key", key
            ):
                raise ValueError("Unsafe fact")
            out.append(
                {
                    "key": key,
                    "path": path,
                    "pointer": key,
                    "complete": kind == "git" and doc.get("all_routes") is True,
                    **meta,
                    "owner": owner,
                    "kind": kind,
                    "value": v,
                    "blob": oid or digest(raw),
                }
            )

    visit(doc.get("facts", doc), "")
    return out
