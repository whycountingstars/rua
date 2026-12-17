import base64
import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main():
    folder = ROOT / "runs/coder_delegate_20261202_154034/delegations/001"
    messages = json.loads((folder / "messages.json").read_text(encoding="utf-8"))[:1]
    content = [messages[0]["content"][0]] + [
        dict(
            type="image_url",
            image_url=dict(
                url="data:image/png;base64,"
                + base64.b64encode((folder / name).read_bytes()).decode()
            ),
        )
        for name in ("agentview.png", "wrist.png")
    ]
    messages[0]["content"] = content
    body = dict(
        model="DAGroup-PKU/PyRUA-Lean-Coder-v0.1-4B",
        messages=messages,
        max_tokens=128,
        temperature=1,
        chat_template_kwargs=dict(enable_thinking=False),
    )
    out = ROOT / "runs/B_plan_20261203/original_guard.json.gz"
    with out.open("xb") as stream:
        stream.write(gzip.compress(json.dumps(body).encode()))
    print(out.stat().st_size)


if __name__ == "__main__":
    main()
