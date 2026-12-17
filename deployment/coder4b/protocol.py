"""Strict Qwen3 Coder XML parsing. Invalid or partial calls never become actions."""

import json
import re
import uuid


def parse_reply(raw, tools, *, truncated=False):
    reasoning = None
    if "</think>" in raw:
        reasoning, raw = raw.split("</think>", 1)
        reasoning = reasoning.removeprefix("<think>").strip()
    if truncated:
        return {
            "role": "assistant",
            "content": raw.strip(),
            "reasoning_content": reasoning,
        }, "length"
    schemas = {x["function"]["name"]: x["function"].get("parameters", {}) for x in tools}
    calls = []
    spans = list(
        re.finditer(r"<tool_call>\s*<function=([^>\s]+)>(.*?)</function>\s*</tool_call>", raw, re.S)
    )
    if raw.count("<tool_call>") != len(spans) or raw.count("</tool_call>") != len(spans):
        raise ValueError("Malformed or incomplete tool envelope")
    for span in spans:
        name, body = span.group(1, 2)
        if name not in schemas:
            raise ValueError("Unknown tool name: " + name)
        args = {}
        parameters = list(re.finditer(r"<parameter=([^>\s]+)>\n?(.*?)\n?</parameter>", body, re.S))
        if re.sub(r"<parameter=([^>\s]+)>\n?(.*?)\n?</parameter>", "", body, flags=re.S).strip():
            raise ValueError("Text outside parameter tags")
        for parameter in parameters:
            key, value = parameter.group(1, 2)
            if key in args:
                raise ValueError("Duplicate parameter: " + key)
            kind = schemas[name].get("properties", {}).get(key, {}).get("type")
            args[key] = value if kind == "string" else json.loads(value)
        from jsonschema import validate

        validate(args, schemas[name])
        calls.append(
            {
                "id": "call_" + uuid.uuid4().hex[:20],
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)},
            }
        )
    content = re.sub(r"<tool_call>.*?</tool_call>", "", raw, flags=re.S).strip()
    msg = {"role": "assistant", "content": content or None}
    if reasoning:
        msg["reasoning_content"] = reasoning
    if calls:
        msg["tool_calls"] = calls
    return msg, "tool_calls" if calls else "stop"
