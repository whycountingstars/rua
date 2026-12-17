import argparse
import base64
import hashlib
import json
import time
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

from PIL import Image

MODEL = "DAGroup-PKU/PyRUA-Lean-Coder-v0.1-4B"
BASE = Path("runs/A_stage_demo_20261208_v1")
CASES = (
    ("normal", 1, "alphabet soup can", "fail"),
    ("normal", 2, "alphabet soup can", "pass"),
    ("normal", 3, "cream cheese box", "fail"),
    ("normal", 4, "cream cheese box", "pass"),
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--endpoint", default="http://127.0.0.1:18831")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    opener = build_opener(ProxyHandler({}))
    with opener.open(args.endpoint + "/health", timeout=10) as response:
        (args.out / "health.json").write_bytes(response.read())
    details = []
    for i, (run, frame, target, expected) in enumerate(CASES):
        source = BASE / run / f"keyframe_{frame:02d}.png"
        frame_file = args.out / f"frame_{i:02d}.png"
        with Image.open(source) as image:
            image.crop((0, 48, 256, 304)).save(frame_file)
        contents = frame_file.read_bytes()
        encoded = base64.b64encode(contents).decode("ascii")
        prompt = (
            f"Is the {target} physically inside the brown basket? "
            "Reply only PASS if clearly inside, FAIL if clearly outside, "
            "or UNKNOWN if the object or its relation to the basket is unclear."
        )
        body = dict(
            model=MODEL,
            temperature=0,
            max_tokens=16,
            max_time_s=15,
            chat_template_kwargs={"enable_thinking": False},
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{encoded}"},
                        },
                        {"type": "text", "text": prompt},
                    ],
                },
            ],
        )
        start = time.perf_counter()
        with opener.open(
            Request(
                args.endpoint + "/v1/chat/completions",
                data=json.dumps(body).encode(),
                headers={"Content-Type": "application/json"},
            ),
            timeout=30,
        ) as response:
            result = json.load(response)
        elapsed = time.perf_counter() - start
        msg = result["choices"][0]
        label = (msg["message"]["content"] or "").strip().lower()
        if label not in {"pass", "fail", "unknown"} or msg["finish_reason"] != "stop":
            label = "unknown"
        row = dict(
            source=str(source),
            image_file=frame_file.name,
            image_sha256=hashlib.sha256(contents).hexdigest(),
            prompt=prompt,
            expected=expected,
            label=label,
            client_wait_s=elapsed,
            response=result,
        )
        details.append(row)
        with (args.out / "cases.jsonl").open("a", encoding="utf-8") as file:
            file.write(json.dumps(row) + "\n")
        print(i, expected, label, elapsed, result["usage"], result["diagnostics"], flush=True)
    summary = dict(
        episode=str(BASE),
        model=MODEL,
        matched=sum(row["label"] == row["expected"] for row in details),
        case_count=len(details),
        total_tokens=sum(row["response"]["usage"]["total_tokens"] for row in details),
        client_wait_s=sum(row["client_wait_s"] for row in details),
        server_inference_s=sum(row["response"]["diagnostics"]["inference_s"] for row in details),
        scope="Cropped RGB replay from a single historical episode with oracle control.",
    )
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
