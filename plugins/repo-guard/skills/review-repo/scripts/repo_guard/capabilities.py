"""Inspect provider prerequisites locally. No credential contents or network probes."""

import importlib.util
import os
import re
import shutil
import subprocess

from .broker import PROVIDERS
from .metadata import redact
from .model_policy import PRIORITY

# Adapter requirements. Local presence is distinct from remote authorization.
SOURCES = {
    "codex": ("Codex login", (), "codex", None),
    "openai": ("API key", ("OPENAI_API_KEY",), None, "repo-guard.yml"),
    "anthropic": ("API key", ("ANTHROPIC_API_KEY",), None, "repo-guard.yml"),
    "azure": ("Azure CLI", ("AZURE_OPENAI_RESOURCE",), "az", "azure-review.yml"),
    "bedrock": ("AWS credential chain", (), None, "cloud-review.yml"),
    "vertex": (
        "Application Default Credentials",
        ("GOOGLE_CLOUD_PROJECT", "GOOGLE_CLOUD_LOCATION"),
        "gcloud",
        "cloud-review.yml",
    ),
    "foundry": ("Azure CLI", ("AZURE_FOUNDRY_RESOURCE",), "az", "cloud-review.yml"),
    "gateway": (
        "HTTPS gateway",
        ("REPO_GUARD_GATEWAY", "REPO_GUARD_GATEWAY_KEY"),
        None,
        None,
    ),
}


def reported_model(raw):
    if (
        isinstance(raw, str)
        and re.fullmatch(
            r"(?:[A-Za-z0-9][A-Za-z0-9._-]{0,59}/)?[A-Za-z0-9][A-Za-z0-9._:-]{0,179}",
            raw,
        )
        and redact(raw) == raw
    ):
        return raw
    return None


def inspect_provider(name):
    auth, keys, executable, workflow = SOURCES[name]
    missing = []
    if name == "anthropic" and os.getenv("ANTHROPIC_FEDERATION_RULE_ID"):
        auth = "Federation"
        keys = ("ANTHROPIC_ORGANIZATION_ID",)
        if not (
            os.getenv("ANTHROPIC_IDENTITY_TOKEN")
            or os.getenv("ANTHROPIC_IDENTITY_TOKEN_FILE")
        ):
            keys += (
                "ACTIONS_ID_TOKEN_REQUEST_URL",
                "ACTIONS_ID_TOKEN_REQUEST_TOKEN",
                "REPO_GUARD_OIDC_AUDIENCE",
            )
        if importlib.util.find_spec("anthropic") is None:
            missing.append("anthropic SDK")
    if name == "bedrock" and importlib.util.find_spec("boto3") is None:
        missing.append("boto3")
    missing.extend(k for k in keys if not os.getenv(k))
    if executable and not shutil.which(executable):
        missing.append(executable)
    if name == "gateway" and not missing:
        from .cloud import gateway

        try:
            gateway()
        except ValueError:
            missing.append("valid HTTPS gateway")
    if name == "codex" and not missing:
        try:
            subprocess.run(
                ["codex", "login", "status"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=True,
                timeout=8,
            )
        except (OSError, subprocess.SubprocessError):
            missing.append("Codex login")
    return {
        "auth_method": auth,
        "local_check": "missing" if missing else "present",
        "missing": missing,
        "remote_auth": "not checked",
        "usage": "no inference request",
        "workflow": workflow,
    }


def matrix(check=None):
    result = {}
    for name in PROVIDERS:
        if check and name != check:
            continue
        auth, _, _, workflow = SOURCES[name]
        result[name] = {
            "reasoning": ["low", "medium", "high"]
            if name in ("codex", "openai", "azure", "foundry")
            else [],
            "needs_model": name != "codex",
            "api_isolation": name != "codex",
            "fast_mode": False,  # Tidak aktif secara bawaan
            "fast_models": list(PRIORITY.get(name, ())),
            "fast_pricing": "Tarif premium, butuh tarif maksimum"
            if name in PRIORITY
            else None,
            "fallback": "same provider only"
            if name in ("openai", "anthropic")
            else None,
            "auth_method": "API key or federation" if name == "anthropic" else auth,
            "workflow": workflow,
            "pricing": "optional estimates via --input-rate and --output-rate",
        }
        if check:
            result[name].update(inspect_provider(name))
    return result


def metrics(panel):
    votes = [v for v in panel["votes"] if not v.get("reused")]
    models = sorted(
        {m for v in votes if (m := reported_model(v.get("reported_model")))}
    )
    duration = None
    if panel.get("finished") and panel.get("started"):
        duration = round(max(0, panel["finished"] - panel["started"]), 3)
    return {
        "provider": panel.get("provider", "unknown"),
        "requested_model": panel.get("model"),
        "reported_models": models,
        "reasoning": panel.get("reasoning"),
        "duration_seconds": duration,
        "result": panel.get("result"),
        "estimated_usd": panel.get("estimated_usd"),
        "requested_mode": panel.get("requested_mode", "auto"),
        "reported_modes": sorted(
            {
                a["actual_mode"]
                for v in votes
                for a in v.get("requests", [])
                if a.get("actual_mode")
            }
        ),
        "actual_usd": panel.get("actual_usd"),
        "billing": "OpenRouter usage.cost"
        if panel.get("actual_usd") is not None
        else "not measured",
        "requests": [a for v in votes for a in v.get("requests", [])],
        "provider_errors": sorted(
            {
                v["provider_error"]
                for v in votes
                if v.get("provider_error")
                in (
                    "auth",
                    "access",
                    "quota",
                    "temporary",
                    "budget",
                    "request",
                    "timeout",
                )
            }
        ),
        "cancelled_before_submission": sum(
            v.get("state") == "cancelled" for v in votes
        ),
        "failed_responses": sum(v.get("state") == "failed" for v in votes),
        "successful_responses": sum(v.get("state") == "done" for v in votes),
    }
