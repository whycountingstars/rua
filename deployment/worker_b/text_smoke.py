import argparse
import json
from pathlib import Path

import httpx
from experiment import MODEL, request, write

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out
    out.mkdir(exist_ok=False)
    tools = [
        dict(
            type="function",
            function=dict(
                name="finish",
                description="Report the result",
                parameters=dict(
                    type="object",
                    properties=dict(status=dict(type="string"), summary=dict(type="string")),
                    required=["status", "summary"],
                    additionalProperties=False,
                ),
            ),
        )
    ]
    messages = [dict(role="user", content="Call finish with status success and summary smoke-ok.")]
    records = []
    with httpx.Client(trust_env=False, timeout=120) as client:
        for index in range(2):
            body = dict(
                model=MODEL,
                messages=messages,
                tools=tools,
                tool_choice="required",
                max_tokens=128,
                temperature=0,
                chat_template_kwargs=dict(enable_thinking=False),
            )
            record = request(client, body, dict(index=index))
            record["passed"] = False
            try:
                message = record["response"]["choices"][0]["message"]
                call = message["tool_calls"][0]
                record["passed"] = call["function"]["name"] == "finish" and json.loads(
                    call["function"]["arguments"]
                ) == dict(status="success", summary="smoke-ok")
                messages += [
                    message,
                    dict(role="tool", tool_call_id=call["id"], content="smoke-ok"),
                    dict(role="user", content="Call finish with the same arguments again."),
                ]
            except (KeyError, IndexError, ValueError):
                pass
            records.append(record)
            write(out / f"request_{index}.json", record)
    result = dict(passed=len(records) == 2 and all(r["passed"] for r in records), records=records)
    write(out / "result.json", result)
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
