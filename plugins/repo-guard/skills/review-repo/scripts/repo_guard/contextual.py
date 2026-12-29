"""Evidence on demand. Only explicit Git paths and the original location are eligible."""

import json
import re

from .inputs import blob, digest, local, safe_path, tree
from .metadata import redact
from .provenance import audit


def prepare(args, run, row, data):
    from .evidence import supplement

    names = getattr(args, "read", [])
    if len(names) > 8:
        raise ValueError("Select up to eight evidence files")
    files = tree(run["rev"]) if names else {}
    extra = {}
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

    if "extended" not in data and "related" not in data:
        return worker(role, kind, data, args, notify)
    initial = {k: v for k, v in data.items() if k not in ("extended", "related")}
    names = list(data.get("related", {}))
    initial["available_evidence"] = names
    initial["review_protocol"] = (
        "If evidence is incomplete, vote needs-review. To request a listed file put READ <exact path> in evidence. Otherwise the coordinator can supply the wider excerpt."
    )
    first = worker(role, kind, initial, args, notify)
    if first.get("state") != "done" or first["verdict"] != "needs-review":
        return first
    request = first["evidence"].removeprefix("READ ").strip()
    selected = [request] if request in names else names
    context = {
        k: v
        for k, v in initial.items()
        if k not in ("review_protocol", "available_evidence")
    }
    if "extended" in data:
        context["source"] = data["extended"]
    context["related"] = {k: data["related"][k] for k in selected}
    notify("expanded evidence")
    final = worker(role, kind, context, args, notify)
    final["first_session"] = first.get("session")
    final["extra_files"] = selected
    if first.get("usage") and final.get("usage"):
        final["usage"] = {
            k: n + first["usage"].get(k, 0) for k, n in final["usage"].items()
        }
    else:
        final["usage"] = None
    return final


def declarations(args, run):
    paths = getattr(args, "deployment", [])
    exports = getattr(args, "connector_export", [])
    if not paths and not exports:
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
    if len(paths) + len(exports) > 12:
        raise ValueError("Limit deployment sources to 12")
    result = []
    for name in paths:
        key = safe_path(name)
        if key not in index or index[key][1] > 65536:
            raise ValueError("Invalid deployment source")
        result.extend(facts(blob(index[key]), key, index[key][0], "git", run))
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
                    "owner": owner,
                    "kind": kind,
                    "value": v,
                    "blob": oid or digest(raw),
                }
            )

    visit(doc.get("facts", doc), "")
    return out
