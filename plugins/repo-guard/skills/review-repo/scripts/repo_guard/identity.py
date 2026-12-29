"""Explicit workload federation. A configured federation must never fall back to a static key."""

import http.client
import json
import os
from pathlib import Path
from urllib.parse import urlencode, urlsplit


def assertion():
    if os.getenv("ANTHROPIC_IDENTITY_TOKEN_FILE"):
        return Path(os.environ["ANTHROPIC_IDENTITY_TOKEN_FILE"]).read_text().strip()
    if os.getenv("ANTHROPIC_IDENTITY_TOKEN"):
        return os.environ["ANTHROPIC_IDENTITY_TOKEN"]
    url = urlsplit(os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"])
    if (
        url.scheme != "https"
        or not url.hostname.endswith(
            (".actions.githubusercontent.com", ".actions.github.com")
        )
        or url.username
        or url.port
    ):
        raise ValueError("Unexpected GitHub identity endpoint")
    audience = urlencode({"audience": os.environ["REPO_GUARD_OIDC_AUDIENCE"]})
    conn = http.client.HTTPSConnection(url.hostname, timeout=15)
    try:
        conn.request(
            "GET",
            url.path + "?" + (url.query + "&" if url.query else "") + audience,
            headers={
                "Authorization": "Bearer "
                + os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"]
            },
        )
        resp = conn.getresponse()
        if resp.status != 200:
            raise ValueError("OIDC unavailable")
        return json.loads(resp.read(65536))["value"]
    finally:
        conn.close()


def federated():
    try:
        from anthropic.lib.credentials import exchange_federation_assertion

        token = exchange_federation_assertion(
            assertion=assertion(),
            organization_id=os.environ["ANTHROPIC_ORGANIZATION_ID"],
            federation_rule_id=os.environ["ANTHROPIC_FEDERATION_RULE_ID"],
            service_account_id=os.getenv("ANTHROPIC_SERVICE_ACCOUNT_ID"),
            workspace_id=os.getenv("ANTHROPIC_WORKSPACE_ID"),
            base_url="https://api.anthropic.com",
        ).token
        if not token:
            raise ValueError("No token")
        return token
    except Exception:  # noqa: BLE001 - SDK errors can carry sensitive data
        raise ValueError(
            "Anthropic federation failed. Check SDK, identity and rule."
        ) from None
