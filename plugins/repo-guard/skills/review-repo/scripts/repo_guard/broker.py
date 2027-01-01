"""Credentialed HTTPS transport. No tools, redirects or user-selected hosts."""

import http.client
import json
import math
import os
import re
import shutil
import subprocess
from pathlib import Path

from . import cloud
from .inputs import digest
from .model_policy import Rejected, routes, total

PROVIDERS = (
    "codex",
    "openai",
    "anthropic",
    "azure",
    "bedrock",
    "vertex",
    "foundry",
    "gateway",
)


def configure(args):
    if getattr(args, "reasoning", None) and args.provider not in (
        "codex",
        "openai",
        "azure",
        "foundry",
    ):
        raise ValueError(
            "Reasoning effort requires Codex or OpenAI-compatible deployment"
        )
    from .metadata import redact

    if args.model and redact(args.model) != args.model:
        raise ValueError("Nama model tidak aman")
    if args.provider == "gateway":
        if not re.fullmatch(
            r"(?:[a-zA-Z0-9][a-zA-Z0-9._-]{0,59}/)?[a-zA-Z0-9][a-zA-Z0-9._-]{0,119}",
            args.model or "",
        ):
            raise ValueError("Nama model gateway tidak valid")
    elif args.provider == "bedrock":
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.:-]{0,179}", args.model or ""):
            raise ValueError("Expected a Bedrock model ID")
    elif (args.provider != "codex" or args.model is not None) and not re.fullmatch(
        r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,119}", args.model or ""
    ):
        raise ValueError("Specify --model (deployment name for Azure)")
    if args.provider == "codex" and args.isolated:
        raise ValueError("AI isolation requires an API provider and Linux bubblewrap")
    if args.isolated and not shutil.which("bwrap"):
        raise ValueError("bubblewrap unavailable. No fallback")
    if (
        not 128 <= args.max_output <= 8192
        or args.budget is not None
        and args.budget <= 0
    ):
        raise ValueError("Use 128..8192 output tokens and a positive budget")
    rates = (args.input_rate, args.output_rate)
    if any(x is not None for x in rates) and not all(
        x is not None and math.isfinite(x) and 0 <= x <= 1e6 for x in rates
    ):
        raise ValueError("Supply both rates in USD per million tokens")
    routes(args)


def token_count(vote):
    u = vote.get("usage") or {}
    if "input_tokens" not in u or "output_tokens" not in u:
        return None
    return u["input_tokens"] + u["output_tokens"]


def reserve(args, run, data, count=3):
    # Admission estimate only. Codex has its own session overhead and output policy.
    estimate = count * (len(json.dumps(data).encode()) + 1024 + args.max_output)
    usage = [token_count(v) for p in run.get("panels", []) for v in p["votes"]]
    usage.extend(
        v.get("unconfirmed_reservation", 0)
        for p in run.get("panels", [])
        for v in p["votes"]
        if not v.get("reused")
    )
    usage.extend(token_count(p) for p in run.get("privacy_checks", []))
    usage.extend(
        token_count(a)
        for a in run.get("attempts", [])
        if a.get("source") == "model" and a.get("state") != "started"
    )
    if args.budget is not None and (
        None in usage or sum(usage) + estimate > args.budget
    ):
        raise ValueError("Budget insufficient or earlier usage unavailable")
    return estimate


def account(panel):
    panel["actual_usd"] = total(panel["votes"], "actual_usd")
    if panel.get("rates"):
        a, b = panel["rates"]
        for vote in panel["votes"]:
            if (
                token_count(vote) is None
                or vote.get("reused")
                or vote.get("state") == "cancelled"
            ):
                continue
            u = vote["usage"]
            vote["estimated_usd"] = (
                a * u["input_tokens"] + b * u["output_tokens"]
            ) / 1e6
        estimate = total(panel["votes"], "estimated_usd")
        if estimate is not None:
            panel["estimated_usd"] = estimate


def exchange(provider, model, body, timeout):
    headers = {"Content-Type": "application/json"}
    if provider == "bedrock":
        return cloud.bedrock(model, body, timeout)
    if provider in ("gateway", "vertex"):
        if provider == "gateway":
            host, endpoint, token = cloud.gateway()
        else:
            host, endpoint, token = cloud.vertex(model)
            body = cloud.vertex_request(body)
        if not token:
            raise ValueError("Missing identity")
        headers["Authorization"] = "Bearer " + token
    elif provider == "anthropic":
        host = "api.anthropic.com"
        endpoint = "/v1/messages"
        headers["anthropic-version"] = "2023-06-01"
        if os.getenv("ANTHROPIC_FEDERATION_RULE_ID"):
            from .identity import federated

            headers["Authorization"] = "Bearer " + federated()
        else:
            headers["x-api-key"] = os.environ["ANTHROPIC_API_KEY"]
    elif provider == "openai":
        host = "api.openai.com"
        endpoint = "/v1/chat/completions"
        headers["Authorization"] = "Bearer " + os.environ["OPENAI_API_KEY"]
    elif provider in ("azure", "foundry"):
        resource = os.environ[
            "AZURE_OPENAI_RESOURCE" if provider == "azure" else "AZURE_FOUNDRY_RESOURCE"
        ]
        if not re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9-]{1,62}", resource):
            raise ValueError("Invalid Azure resource")
        host = resource + ".openai.azure.com"
        endpoint = (
            "/openai/deployments/" + model + "/chat/completions?api-version=2024-10-21"
        )
        if provider == "foundry":
            host = resource + ".services.ai.azure.com"
            endpoint = "/openai/v1/chat/completions"
        token = (
            subprocess.check_output(
                [
                    "az",
                    "account",
                    "get-access-token",
                    "--resource",
                    "https://cognitiveservices.azure.com",
                    "--query",
                    "accessToken",
                    "-o",
                    "tsv",
                ],
                timeout=30,
                stderr=subprocess.DEVNULL,
            )
            .decode()
            .strip()
        )
        if not token:
            raise ValueError("Missing Azure identity")
        headers["Authorization"] = "Bearer " + token
    else:
        raise ValueError("Unknown provider")
    conn = http.client.HTTPSConnection(host, timeout=timeout)
    try:
        conn.request("POST", endpoint, json.dumps(body), headers)
        response = conn.getresponse()
        if response.status != 200:
            raise Rejected(response.status)
        raw = response.read(1_048_577)
        if len(raw) > 1_048_576:
            raise ValueError("Response too large")
        return cloud.vertex_response(raw) if provider == "vertex" else raw.decode()
    finally:
        conn.close()


def transform(operation, payload, isolated):
    from .text_worker import process

    if not isolated:
        return process(operation, payload)
    cmd = [
        "bwrap",
        "--unshare-all",
        "--die-with-parent",
        "--new-session",
        "--clearenv",
        "--cap-drop",
        "ALL",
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
        "--tmpfs",
        "/tmp",
        "--chdir",
        "/tmp",
        "--ro-bind",
        str(Path(__file__).with_name("text_worker.py").resolve()),
        "/worker.py",
        "/usr/bin/python3",
        "-ISB",
        "/worker.py",
        operation,
    ]
    out = subprocess.check_output(
        cmd,
        input=json.dumps(payload).encode(),
        env={"PATH": "/usr/bin:/bin"},
        timeout=15,
        stderr=subprocess.DEVNULL,
    )
    return json.loads(out)


def is_openrouter(args):
    if args.provider != "gateway":
        return False
    if hasattr(args, "openrouter"):
        return args.openrouter
    return (
        os.environ.get("REPO_GUARD_GATEWAY", "").rstrip("/")
        == "https://openrouter.ai/api/v1"
    )


def api_vote(args, role, prompt, options, notify):
    spec = {
        "model": args.model,
        "provider": args.provider,
        "options": options,
        "limit": args.max_output,
        "fast": getattr(args, "fast", False),
        "reasoning": getattr(args, "reasoning", None),
    }
    notify("preparing")
    body = transform("request", dict(spec, prompt=prompt), args.isolated)
    notify("reviewing")
    raw = exchange(args.provider, args.model, body, args.timeout)
    notify("validating")
    v = transform("response", dict(spec, raw=raw), args.isolated)
    from .capabilities import reported_model
    from .inputs import clean
    from .metadata import redact

    if v["verdict"] not in options:
        raise ValueError("Unknown verdict")
    return {
        "actor": role,
        "state": "done",
        "session": digest(clean(v["id"]).encode())[:16],
        "usage": v["usage"],
        "actual_mode": v["actual_mode"],
        "actual_usd": v["cost"] if is_openrouter(args) else None,
        "reported_model": reported_model(v.get("reported_model")),
        "evidence": redact(clean(v["evidence"], 24000 if role == "author" else 1024)),
        "verdict": v["verdict"],
        "severity": v.get("severity", "unknown"),
    }
