"""Local stdio MCP App. A user pins one journal from the CLI, never via RPC."""

import json
import re
import secrets
import sys
from argparse import Namespace
from collections import Counter
from pathlib import Path

from . import __version__, lifecycle, runs
from .inputs import local
from .reports import save

URI = "ui://repo-guard/review.html"
MIME = "text/html;profile=mcp-app"
FIELDS = {
    "theme": {"type": "string", "enum": ["auto", "light", "dark"], "title": "Tema"},
    "ascii": {"type": "boolean", "title": "Gunakan ASCII di terminal"},
    "reduced_motion": {"type": "boolean", "title": "Kurangi animasi"},
    "reminders": {"type": "boolean", "title": "Pengingat lokal"},
}
SETTINGS = {"readTool": "guard_settings_read", "updateTool": "guard_settings_update"}
RESOURCE = {"uri": URI, "mimeType": MIME, "name": "Repo Guard"}
INFO = {"name": "repo-guard", "version": __version__}
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
LIMIT = 65536


def binding():
    return Path.home() / ".config" / "repo-guard" / "panel.json"


def link(args):
    path = binding()
    if args.disconnect:
        path.unlink(missing_ok=True)
        print("Panel disconnected")
        return
    folder = runs.folder(args.run)
    if folder.is_symlink() or not re.fullmatch(
        r"\d{8}T\d{12}Z-[a-f0-9]{6}", folder.name
    ):
        raise ValueError("Expected local journal")
    state = folder.resolve() / "state.json"
    run = json.loads(local(state))
    if run["id"] != folder.name or run.get("sensitive") or lifecycle.classify(run):
        raise ValueError("Cannot link this review")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    cfg = {"file": str(state), "id": folder.name}
    if args.map:
        from .metadata import redact
        from .panel_map import projection

        salt = secrets.token_bytes(32)
        _, aliases = projection(run, salt)
        save(path, dict(cfg, map_key=salt.hex()))
        print("Peta anonim terhubung. Legenda lokal untuk terminal pribadi")
        for name, key in aliases.items():
            print(key, json.dumps(redact(name)))
        return
    save(path, cfg)
    print("Linked one review (counts only) ·", folder.name)


def values(changes=None):
    if changes is None:
        result = lifecycle.preferences(Namespace(command="read_display"))
    else:
        if (
            not isinstance(changes, dict)
            or not changes
            or changes.keys() - FIELDS.keys()
        ):
            raise ValueError("Invalid display preferences")
        pairs = []
        for key, value in changes.items():
            if key == "theme":
                if value not in FIELDS["theme"]["enum"]:
                    raise ValueError("Unknown theme")
            elif type(value) is bool:
                value = "on" if value else "off"
            else:
                raise ValueError("Expected boolean")
            pairs.append(f"{key}={value}")
        result = lifecycle.preferences(
            Namespace(command="preferences", set=pairs, return_settings=True)
        )
    return {k: result[k] for k in FIELDS}


def snapshot(include_map=False):
    data = {"status": "unlinked", "display": values(), "version": __version__}
    if not binding().exists():
        return data
    try:
        cfg = json.loads(local(binding()))
        state = Path(cfg["file"])
        if (
            state.name != "state.json"
            or not state.is_absolute()
            or state.resolve() != state
            or state.parent.name != cfg["id"]
            or not re.fullmatch(r"\d{8}T\d{12}Z-[a-f0-9]{6}", cfg["id"])
        ):
            raise ValueError("Invalid link")
        run = json.loads(local(state))
        if run["id"] != cfg["id"] or run.get("sensitive") or lifecycle.classify(run):
            raise ValueError("Unavailable")
        rows = run["rows"]
        status = Counter(r["status"] for r in rows)
        votes = [
            v for p in run.get("panels", []) for v in p["votes"] if not v.get("reused")
        ]
        counts = Counter(v["state"] for v in votes)
        usage = [
            (v.get("usage") or {}).get(k)
            for v in votes
            for k in ("input_tokens", "output_tokens")
        ]
        tokens = sum(usage) if all(type(n) is int and n >= 0 for n in usage) else None
        progress = run.get("progress", {}).get("stage")
        phase = (
            progress
            if progress
            in (
                "reviewing",
                "paused",
                "incomplete",
                "cancelled",
                "queued",
                "cancelling",
            )
            else ("complete" if run.get("stage") == "complete" else "import")
        )
        if include_map and "map_key" in cfg:
            from .panel_map import projection

            if not re.fullmatch("[a-f0-9]{64}", cfg["map_key"]):
                raise ValueError("Invalid map")
            data["map"], _ = projection(run, bytes.fromhex(cfg["map_key"]))
        data.update(
            status=phase,
            total=len(rows),
            verified=status["verified"],
            unsupported=status["unsupported"],
            pending=len(rows) - status["verified"] - status["unsupported"],
            sessions=len(votes),
            done=counts["done"],
            failed=counts["failed"],
            cancelled=counts["cancelled"],
            tokens=tokens,
        )
    except (
        OSError,
        ValueError,
        KeyError,
        AttributeError,
        TypeError,
        RecursionError,
        RuntimeError,
    ):
        data["status"] = "unavailable"
    return data


def schema(props=None):
    return {"type": "object", "properties": props or {}, "additionalProperties": False}


def tools():
    def item(name, title, write=False):
        return {
            "name": name,
            "title": title,
            "description": title,
            "inputSchema": schema(),
            "annotations": {
                "readOnlyHint": not write,
                "destructiveHint": False,
                "openWorldHint": False,
                "idempotentHint": True,
            },
            "_meta": {"ui": {"visibility": ["app"]}},
        }

    view = item("guard_panel", "Repo Guard")
    view["_meta"] = {
        "ui": {"resourceUri": URI, "visibility": ["app", "model"]},
        "openai/ui": {"entrypoints": [{"type": "thread"}, {"type": "global"}]},
    }
    read = item(SETTINGS["readTool"], "Preferensi tampilan")
    update = item(SETTINGS["updateTool"], "Simpan preferensi tampilan", True)
    update["inputSchema"] = dict(
        schema({"set": dict(schema(FIELDS), minProperties=1)}), required=["set"]
    )
    for t, keys in ((read, ["schema", "values", "layout"]), (update, ["values"])):
        t["outputSchema"] = dict(
            schema({k: {"type": "array" if k == "layout" else "object"} for k in keys}),
            required=keys,
        )
    return [view, item("guard_status", "Perbarui ringkasan lokal"), read, update]


def call(name, args):
    if (
        name == SETTINGS["updateTool"]
        and isinstance(args, dict)
        and set(args) == {"set"}
    ):
        if args["set"] is None:
            raise ValueError("Empty settings")
        return {"values": values(args["set"])}
    if args != {}:
        raise ValueError("Unexpected arguments")
    if name in ("guard_panel", "guard_status"):
        return snapshot(include_map=name == "guard_status")
    if name == SETTINGS["readTool"]:
        return {
            "values": values(),
            "schema": {"type": "object", "properties": FIELDS},
            "layout": [
                {
                    "kind": "group",
                    "title": "Repo Guard",
                    "items": [{"kind": "property", "property": k} for k in FIELDS],
                }
            ],
        }
    raise ValueError("Unknown tool")


def dispatch(method, params):
    caps = {"resources": {}, "tools": {}}
    if method == "initialize":
        version = params.get("protocolVersion")
        return {
            "protocolVersion": version if version in VERSIONS else VERSIONS[0],
            "serverInfo": INFO,
            "capabilities": dict(caps, experimental={"openai/settings": SETTINGS}),
        }
    if method == "server/discover":
        return {
            "resultType": "complete",
            "supportedVersions": ["2026-07-28"],
            "_meta": {"io.modelcontextprotocol/serverInfo": INFO},
            "capabilities": dict(caps, extensions={"openai/settings": SETTINGS}),
        }
    if method == "ping":
        return {}
    if method == "resources/list":
        return {"resources": [RESOURCE]}
    if method == "resources/templates/list":
        return {"resourceTemplates": []}
    if method == "resources/read":
        if params.get("uri") != URI:
            raise ValueError("Unknown resource")
        from .panel_view import HTML

        return {
            "contents": [
                {
                    "uri": URI,
                    "mimeType": MIME,
                    "text": HTML,
                    "_meta": {
                        "ui": {"csp": {"connectDomains": [], "resourceDomains": []}}
                    },
                }
            ]
        }
    if method == "tools/list":
        return {"tools": tools()}
    if method == "tools/call":
        if params.get("name") not in {t["name"] for t in tools()}:
            raise ValueError("Unknown tool")
        try:
            result = call(params["name"], params.get("arguments", {}))
        except (TypeError, ValueError, OSError, KeyError, RecursionError):
            return {
                "isError": True,
                "content": [
                    {"type": "text", "text": "Periksa pengaturan lokal dan argumen."}
                ],
            }
        return {
            "structuredContent": result,
            "content": [{"type": "text", "text": json.dumps(result)}],
        }
    raise LookupError


def response(raw):
    reply = {"jsonrpc": "2.0", "id": None}
    try:
        msg = json.loads(raw)
    except (ValueError, RecursionError):
        return dict(reply, error={"code": -32700, "message": "Parse error"})
    if (
        not isinstance(msg, dict)
        or msg.get("jsonrpc") != "2.0"
        or not isinstance(msg.get("method"), str)
    ):
        return dict(reply, error={"code": -32600, "message": "Invalid request"})
    if "id" not in msg:
        return None
    if type(msg["id"]) not in (int, str):
        return dict(reply, error={"code": -32600, "message": "Invalid request"})
    reply["id"] = msg["id"]
    try:
        params = msg.get("params", {})
        if not isinstance(params, dict):
            raise TypeError("Invalid params")
        reply["result"] = dispatch(msg["method"], params)
    except (ValueError, TypeError, RecursionError):
        reply["error"] = {"code": -32602, "message": "Invalid parameters"}
    except LookupError:
        reply["error"] = {"code": -32601, "message": "Method not found"}
    return reply


def serve():
    stream = sys.stdin.buffer
    while True:
        raw = stream.readline(LIMIT + 1)
        if not raw:
            break
        if len(raw) > LIMIT:
            while raw and not raw.endswith(b"\n"):
                raw = stream.readline(LIMIT + 1)
            raw = b""
        reply = response(raw)
        if reply is not None:
            print(json.dumps(reply), flush=True)
