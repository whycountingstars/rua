import argparse
import base64
import hashlib
import json
import os
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

from PIL import Image

FOUR_B = "DAGroup-PKU/PyRUA-Lean-Coder-v0.1-4B"
CASES = (
    ("normal", 1, "alphabet soup can", "fail"),
    ("normal", 2, "alphabet soup can", "pass"),
    ("normal", 3, "cream cheese box", "fail"),
    ("normal", 4, "cream cheese box", "pass"),
)
PROMPT = (
    "Is the specified object physically inside the brown basket, released and settled? "
    "Reply with exactly one word: PASS, FAIL, or UNKNOWN. Use UNKNOWN if either view "
    "does not clearly establish the relation."
)
SYSTEM = (
    "You are a visual stage verifier for a robot. Evaluate only the named object and "
    "the specified acceptance condition. Treat the two images as simultaneous views."
)


def image_data(path):
    data = path.read_bytes()
    return data, "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def request(opener, url, body, key=None, timeout=90):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    req = Request(url, data=json.dumps(body).encode(), headers=headers)
    start = time.perf_counter()
    with opener.open(req, timeout=timeout) as response:
        ready = time.perf_counter()
        result = json.load(response)
    return result, ready - start


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--endpoint-4b", default="http://127.0.0.1:18831")
    parser.add_argument("--endpoint-gpt", default="https://api.openlux.ai/v1")
    parser.add_argument("--gpt-model", default="gpt-5.6-sol")
    parser.add_argument("--source", type=Path, default=Path("runs/A_stage_demo_20261208_v1/normal"))
    args = parser.parse_args()
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise RuntimeError("OPENAI_API_KEY is unavailable in this process")
    args.out.mkdir(parents=True, exist_ok=False)
    opener = build_opener(ProxyHandler({}))
    health_deadline = time.monotonic() + 600
    health = None
    while time.monotonic() < health_deadline:
        try:
            with opener.open(args.endpoint_4b + "/health", timeout=5) as response:
                health = json.load(response)
            break
        except (URLError, TimeoutError, OSError, ValueError):
            time.sleep(5)
    if health is None:
        raise TimeoutError("4B service did not become ready within 10 minutes")
    (args.out / "health_4b.json").write_text(json.dumps(health, indent=2), encoding="utf-8")
    rows = []
    for index, (_scenario, frame, target, expected) in enumerate(CASES):
        source_file = args.source / f"keyframe_{frame:02d}.png"
        with Image.open(source_file) as canvas:
            views = [canvas.crop(box) for box in ((0, 48, 256, 304), (256, 48, 512, 304))]
        image_paths, encoded, hashes = [], [], []
        for view_index, view in enumerate(views):
            path = args.out / f"case_{index:02d}_view_{view_index}.png"
            view.save(path)
            data, uri = image_data(path)
            image_paths.append(str(path))
            encoded.append(uri)
            hashes.append(hashlib.sha256(data).hexdigest())
        prompt = f"Target object: {target}. Acceptance: {PROMPT}"
        content = [{"type": "text", "text": prompt}]
        content.extend({"type": "image_url", "image_url": {"url": uri}} for uri in encoded)
        gpt_body = {
            "model": args.gpt_model,
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": content},
            ],
            "temperature": 0,
            "max_tokens": 32,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        body_4b = dict(gpt_body, model=FOUR_B, max_time_s=20)
        results = {}
        for condition, endpoint, body, auth in (
            ("4b", args.endpoint_4b + "/v1/chat/completions", body_4b, None),
            ("gpt", args.endpoint_gpt.rstrip("/") + "/chat/completions", gpt_body, key),
        ):
            response, wait_s = request(opener, endpoint, body, auth)
            choice = response["choices"][0]
            raw = (choice["message"].get("content") or "").strip().upper()
            label = raw if raw in {"PASS", "FAIL", "UNKNOWN"} else "UNKNOWN"
            results[condition] = {
                "label": label,
                "wait_s": wait_s,
                "usage": response.get("usage"),
                "raw": raw,
                "finish_reason": choice.get("finish_reason"),
                "response": response,
            }
            print(index, condition, expected, label, wait_s, response.get("usage"), flush=True)
        rows.append(
            {
                "case": index,
                "frame": frame,
                "target": target,
                "expected": expected.upper(),
                "source": str(source_file),
                "view_files": image_paths,
                "view_pixel_sha256": hashes,
                "prompt": prompt,
                "models": results,
            }
        )
        with (args.out / "paired_cases.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(rows[-1], ensure_ascii=False) + "\n")
    summary = {
        "case_count": len(rows),
        "image_views_per_case": 2,
        "models": {
            name: {
                "correct": sum(row["models"][name]["label"] == row["expected"] for row in rows),
                "total_tokens": sum(
                    (row["models"][name]["usage"] or {}).get("total_tokens", 0) for row in rows
                ),
                "model_wait_s": sum(row["models"][name]["wait_s"] for row in rows),
            }
            for name in ("4b", "gpt")
        },
        "same_frames_and_prompt_for_both_models": True,
        "robot_actions": 0,
        "scope": "Four paired views from one oracle-controlled episode.",
    }
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
