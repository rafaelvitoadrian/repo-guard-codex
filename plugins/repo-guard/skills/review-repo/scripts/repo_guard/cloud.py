"""Adapters for user-selected text-only review providers."""

import json
import os
import re
import subprocess
from urllib.parse import urlsplit


def gateway():
    target = urlsplit(os.environ["REPO_GUARD_GATEWAY"])
    if (
        target.scheme != "https"
        or not target.hostname
        or target.username is not None
        or target.password is not None
        or target.query
        or target.fragment
        or target.port not in (443, None)
        or not re.fullmatch(r"[A-Za-z0-9.-]+", target.hostname)
        or not re.fullmatch(r"[/A-Za-z0-9_.-]*", target.path)
    ):
        raise ValueError(
            "Supply the gateway's HTTPS base URL without credentials or query"
        )
    return (
        target.hostname,
        target.path.rstrip("/") + "/chat/completions",
        os.environ["REPO_GUARD_GATEWAY_KEY"],
    )


def vertex(model):
    project = os.environ["GOOGLE_CLOUD_PROJECT"]
    region = os.environ["GOOGLE_CLOUD_LOCATION"]
    if not all(re.fullmatch("[a-z0-9-]+", x) for x in (project, region)):
        raise ValueError("Invalid project or region")
    host = (region + "-" if region != "global" else "") + "aiplatform.googleapis.com"
    token = (
        subprocess.check_output(
            ["gcloud", "auth", "application-default", "print-access-token"],
            timeout=30,
            stderr=subprocess.DEVNULL,
        )
        .decode()
        .strip()
    )
    return (
        host,
        f"/v1/projects/{project}/locations/{region}/publishers/google/models/{model}:generateContent",
        token,
    )


def normalize(identifier, text, usage):
    return json.dumps(
        {
            "id": identifier,
            "choices": [{"finish_reason": "stop", "message": {"content": text}}],
            "usage": {"prompt_tokens": usage[0], "completion_tokens": usage[1]},
        }
    )


def vertex_request(body):
    return {
        "systemInstruction": {"parts": [{"text": body["messages"][0]["content"]}]},
        "contents": [
            {"role": "user", "parts": [{"text": body["messages"][1]["content"]}]}
        ],
        "generationConfig": {
            "responseMimeType": "application/json",
            "maxOutputTokens": body["max_completion_tokens"],
        },
    }


def vertex_response(raw):
    doc = json.loads(raw)
    choice = doc["candidates"][0]
    parts = choice["content"]["parts"]
    if choice["finishReason"] != "STOP" or len(parts) != 1:
        raise ValueError("Incomplete Vertex response")
    u = doc["usageMetadata"]
    return normalize(
        doc["responseId"],
        parts[0]["text"],
        (u["promptTokenCount"], u["totalTokenCount"] - u["promptTokenCount"]),
    )


def bedrock(model, body, timeout):
    try:
        import boto3
        from botocore.config import Config
    except ImportError as exc:
        raise ValueError("Install boto3 for Bedrock") from exc
    try:
        client = boto3.session.Session().client(
            "bedrock-runtime",
            config=Config(
                read_timeout=timeout,
                connect_timeout=min(timeout, 20),
                retries={"total_max_attempts": 1},
                ignore_configured_endpoint_urls=True,
            ),
        )
        res = client.converse(
            modelId=model,
            system=[{"text": body["messages"][0]["content"]}],
            messages=[
                {"role": "user", "content": [{"text": body["messages"][1]["content"]}]}
            ],
            inferenceConfig={"maxTokens": body["max_completion_tokens"]},
        )
    except Exception as exc:
        raise ValueError("Bedrock request failed") from exc
    parts = res["output"]["message"]["content"]
    if res["stopReason"] != "end_turn" or len(parts) != 1:
        raise ValueError("Incomplete Bedrock response")
    return normalize(
        res["ResponseMetadata"]["RequestId"],
        parts[0]["text"],
        (res["usage"]["inputTokens"], res["usage"]["outputTokens"]),
    )
