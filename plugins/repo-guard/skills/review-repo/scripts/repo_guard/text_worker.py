"""Standalone text-only API codec. Also runs in a networkless mount namespace."""

import json
import sys


def process(operation, spec):
    anthropic = spec["provider"] == "anthropic"
    if operation == "request":
        instruction = (
            'Return exactly one JSON object with keys "verdict", "severity" (unknown, info, low, medium, high or critical) and "evidence" (a short single-line string). Allowed verdicts: '
            + json.dumps(spec["options"])
        )
        body = {"messages": [{"role": "user", "content": spec["prompt"]}]}
        if spec["provider"] != "azure":
            body["model"] = spec["model"]
        if anthropic:
            body.update(system=instruction, max_tokens=spec["limit"])
        else:
            body["messages"].insert(0, {"role": "system", "content": instruction})
            body.update(
                max_completion_tokens=spec["limit"],
                response_format={"type": "json_object"},
            )
        if spec.get("reasoning"):
            body["reasoning_effort"] = spec["reasoning"]
        return body
    doc = json.loads(spec["raw"])
    u = doc["usage"]
    if anthropic:
        if (
            doc["stop_reason"] != "end_turn"
            or len(doc["content"]) != 1
            or doc["content"][0]["type"] != "text"
        ):
            raise ValueError("Incomplete message")
        answer = doc["content"][0]["text"]
        usage = {k: u[k] for k in ("input_tokens", "output_tokens")}
    else:
        item = doc["choices"][0]
        if (
            item["finish_reason"] != "stop"
            or item["message"].get("tool_calls")
            or item["message"].get("refusal")
        ):
            raise ValueError("Incomplete response")
        answer = item["message"]["content"]
        usage = {
            "input_tokens": u["prompt_tokens"],
            "output_tokens": u["completion_tokens"],
        }
    vote = json.loads(answer)
    if (
        vote.get("severity", "unknown")
        not in ("unknown", "info", "low", "medium", "high", "critical")
        or not doc["id"]
        or vote["verdict"] not in spec["options"]
        or any(type(n) is not int or not 0 <= n < 10**9 for n in usage.values())
    ):
        raise ValueError("Invalid vote")
    return {
        "id": doc["id"],
        "reported_model": doc.get("model"),
        "severity": vote.get("severity", "unknown"),
        "verdict": vote["verdict"],
        "evidence": vote["evidence"],
        "usage": usage,
    }


if __name__ == "__main__":
    print(json.dumps(process(sys.argv[1], json.load(sys.stdin))))
