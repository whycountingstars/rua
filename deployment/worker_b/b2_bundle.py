import base64
import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def image_url(path):
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()


def main():
    historical = ROOT / "runs/coder_delegate_20261202_154034/delegations/001"
    original = json.loads((historical / "messages.json").read_text(encoding="utf-8"))[0]
    images = {name: image_url(historical / name) for name in ["agentview.png", "wrist.png"]}
    text = original["content"][0]["text"]
    tools = [
        dict(
            type="function",
            function=dict(
                name="python",
                description=(
                    "Run Python in your persistent session with robo, np, math and time. "
                    "Returns Python output, exceptions and explicitly requested images. "
                    "finish(status, summary) returns your report."
                ),
                parameters=dict(
                    type="object", properties=dict(code=dict(type="string")), required=["code"]
                ),
            ),
        ),
        dict(
            type="function",
            function=dict(
                name="finish",
                description="Return factual measurements and unknowns",
                parameters=dict(
                    type="object",
                    properties=dict(
                        status=dict(type="string", enum=["success", "failure", "stuck"]),
                        summary=dict(type="string"),
                    ),
                    required=["status", "summary"],
                ),
            ),
        ),
    ]
    modified = text.replace(
        "In agentview_high the blue/yellow soup can is near row 450,col 430. ",
        "Locate the blue/yellow soup can from the attached images without a supplied pixel. ",
    )
    import re

    modified = re.sub(
        r"Current robot state: State\(.*?\)\n\nAPI reminders:",
        "Current robot state: frame step 0.\n\nAPI reminders:",
        modified,
        flags=re.S,
    )
    bundle = dict(
        images=images,
        tools=tools,
        original_text=text,
        localization_text=modified,
        original_text_sha256=hashlib.sha256(text.encode()).hexdigest(),
        limitation=(
            "Historical role/API text retained; tool schemas reconstructed. "
            "Not exact paper runtime."
        ),
    )
    out = ROOT / "runs/B2_plan_20261203/historical_prompt.json.gz"
    with out.open("xb") as stream:
        stream.write(gzip.compress(json.dumps(bundle).encode()))
    print(
        json.dumps(
            dict(
                bytes=out.stat().st_size,
                full_prompt_chars=len(text),
                localization_chars=len(modified),
            )
        )
    )


if __name__ == "__main__":
    main()
