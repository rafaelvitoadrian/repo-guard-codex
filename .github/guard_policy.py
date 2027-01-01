"""Decide which Actions stages are allowed before loading any provider credentials."""

import hashlib
import json
import os
import subprocess
from pathlib import Path


def test_environment(env):
    """Accept a fixed test profile and literal, non-secret values. No host lookup."""
    if not env.get("PATCH_TEST") and not env.get("TEST_ENV"):
        return None
    raw = env.get("TEST_ENV") or "{}"
    allowed = {"NODE_ENV": "test", "TZ": "UTC", "CI": "true"}

    def validate(pairs):
        if len(pairs) != len(dict(pairs)):
            raise ValueError
        return dict(pairs)

    try:
        if env.get("PATCH_TEST") != "unittest" or len(raw) > 512:
            raise ValueError
        values = json.loads(raw, object_pairs_hook=validate)
        if not isinstance(values, dict) or any(
            key not in allowed or value != allowed[key] for key, value in values.items()
        ):
            raise ValueError
        return values
    except (ValueError, RecursionError):
        raise ValueError("Profil tes atau variabel tes tidak diizinkan") from None


def threshold(event_name, env):
    """Resolve the workflow gate once. Only the chosen value can reach an output."""
    special = event_name in ("schedule", "workflow_dispatch")
    value = (env.get("SCHEDULE_THRESHOLD") if special else None) or env.get(
        "THRESHOLD"
    ) or "high"
    if value not in ("off", "info", "low", "medium", "high", "critical"):
        raise ValueError("Ambang CI tidak dikenal")
    return value


def policy(event, name, repo, env):
    pr = event.get("pull_request", {})
    if name == "pull_request" and not pr:
        raise ValueError("Missing PR metadata")
    external = bool(pr and pr["head"]["repo"]["full_name"] != repo)
    draft = bool(pr.get("draft") and env.get("DRAFTS") != "true")
    if external and env.get("FORK_POLICY") == "deny":
        raise ValueError("External PR denied by policy")
    author = pr.get("user", {})
    trusted = {s.strip().lower() for s in env.get("BOTS", "").split(",") if s.strip()}
    bot = author.get("type") == "Bot" and author.get("login", "").lower() not in trusted
    main = env.get("GITHUB_REF", "refs/heads/main") == "refs/heads/main"
    return {
        "threshold": threshold(name, env),
        "local": not draft,
        "trusted": not (external or draft or bot),
        "model": not (external or draft or bot)
        and env.get("AI") == "true"
        and (name == "pull_request" or (main and name in ("schedule", "workflow_dispatch"))),
    }


def signature(event, repo, settings):
    pr = event.get("pull_request", {})
    data = [
        repo,
        pr.get("number"),
        pr.get("head", {}).get("sha"),
        pr.get("base", {}).get("sha"),
        settings,
    ]
    return (
        "review-"
        + hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    )


def previous(event, repo, key):
    if event.get("action") != "edited" or not set(event.get("changes", {})) <= {
        "title",
        "body",
    }:
        return False

    def query(resource):
        return json.loads(
            subprocess.check_output(
                ["gh", "api", f"repos/{repo}/actions/{resource}"], timeout=20
            )
        )

    try:
        for a in query("artifacts?name=" + key + "&per_page=5")["artifacts"]:
            if a["expired"] or a["name"] != key:
                continue
            run = query("runs/" + str(int(a["workflow_run"]["id"])))
            if (
                run["path"] == ".github/workflows/repo-guard.yml"
                and run["conclusion"] == "success"
                and run["event"] == "pull_request"
                and run["head_repository"]["full_name"] == repo
                and any(
                    p["number"] == event["number"]
                    and all(
                        p[k]["sha"] == event["pull_request"][k]["sha"]
                        for k in ("head", "base")
                    )
                    for p in run["pull_requests"]
                )
            ):
                return True
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return False
    return False


if __name__ == "__main__":
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    repo = os.environ["GITHUB_REPOSITORY"]
    stages = policy(event, os.environ["GITHUB_EVENT_NAME"], repo, os.environ)
    if stages["model"] and os.getenv("FIXES") == "true":
        test_environment(os.environ)
    key = signature(
        event,
        repo,
        {
            k: os.getenv(k)
            for k in (
                "MODEL",
                "PROVIDER",
                "REASONING",
                "LIMIT",
                "FIXES",
                "PATCH_TEST",
                "TEST_ENV",
                "BUDGET",
                "RULE",
                "ORG",
                "THRESHOLD",
                "MINIMUM",
                "INLINE",
                "SUGGEST",
                "POLICY",
                "EFFORT",
            )
        },
    )
    reuse = stages["model"] and previous(event, repo, key)
    stages["reuse"] = reuse
    stages["model"] &= not reuse
    print("Reusing successful reviewer verdict" if reuse else "Selected stages", stages)
    with open(os.environ["GITHUB_OUTPUT"], "a") as f:
        for name, value in stages.items():
            print(name + "=" + str(value).lower(), file=f)
        print("key=" + key, file=f)
    if os.getenv("GITHUB_STEP_SUMMARY") and os.environ["GITHUB_EVENT_NAME"] in (
        "push",
        "pull_request",
    ):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            print(
                "### Repo Guard\nReview the changed files and the current report before merging.",
                file=summary,
            )
