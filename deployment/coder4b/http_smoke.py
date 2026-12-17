"""Real 4B tool-envelope roundtrip; no generated code is executed."""

import json
import time
from datetime import datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
MODEL = "DAGroup-PKU/PyRUA-Lean-Coder-v0.1-4B"


def main():
    out = ROOT / "runs" / ("coder_http_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
    out.mkdir(parents=True)
    tools = [
        {
            "type": "function",
            "function": {
                "name": "finish",
                "description": "Report the result.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "status": {"type": "string", "enum": ["success", "failure"]},
                        "summary": {"type": "string"},
                    },
                    "required": ["status", "summary"],
                    "additionalProperties": False,
                },
            },
        }
    ]
    messages = [
        {
            "role": "user",
            "content": (
                "Call finish with status success and summary smoke-ok. Do not use any other tool."
            ),
        }
    ]
    records = []
    with httpx.Client(timeout=150, trust_env=False) as client:
        for index in range(2):
            body = dict(
                model=MODEL,
                messages=messages,
                tools=tools,
                tool_choice="required",
                max_tokens=128,
                temperature=0,
                chat_template_kwargs={"enable_thinking": False},
            )
            start = time.perf_counter()
            record = {"index": index, "request": json.loads(json.dumps(body)), "passed": False}
            try:
                response = client.post("http://127.0.0.1:18829/v1/chat/completions", json=body)
                record.update(http_status=response.status_code, response=response.json())
                response.raise_for_status()
                message = response.json()["choices"][0]["message"]
                calls = message.get("tool_calls", [])
                assert len(calls) == 1 and calls[0]["function"]["name"] == "finish", (
                    "Missing/wrong tool envelope"
                )
                args = json.loads(calls[0]["function"]["arguments"])
                assert args == {"status": "success", "summary": "smoke-ok"}, "Wrong tool arguments"
                record["passed"] = True
                messages.append(message)
                messages.append(
                    {"role": "tool", "tool_call_id": calls[0]["id"], "content": "smoke-ok"}
                )
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            "The tool returned smoke-ok. Call finish with "
                            "status success and summary smoke-ok again."
                        ),
                    }
                )
            except Exception as exc:
                record["error"] = f"{type(exc).__name__}: {exc}"
            record["wall_s"] = time.perf_counter() - start
            records.append(record)
            (out / f"request_{index:02}.json").write_text(
                json.dumps(record, ensure_ascii=False, indent=2)
            )
            print(
                json.dumps(
                    {k: record.get(k) for k in ("index", "passed", "wall_s", "error")},
                    ensure_ascii=False,
                ),
                flush=True,
            )
            if not record["passed"]:
                break
    result = dict(
        scope="Real model text tool calling and replay; no robot actions or task success",
        passed=len(records) == 2 and all(r["passed"] for r in records),
        records=records,
    )
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print("OUTPUT", out)


if __name__ == "__main__":
    main()
