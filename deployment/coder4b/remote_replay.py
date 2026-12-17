"""Measure actual model replies over node-local HTTP, independent of SSH forwarding."""

import base64
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path("/home/wangxiaoyu/rua")
MODEL = "DAGroup-PKU/PyRUA-Lean-Coder-v0.1-4B"


def main():
    out = ROOT / "logs" / ("coder_replay_" + time.strftime("%Y%m%d_%H%M%S"))
    out.mkdir()
    image_url = (
        "data:image/png;base64,"
        + base64.b64encode((ROOT / "agentview_high.png").read_bytes()).decode()
    )
    prompt = (
        "Locate alphabet_soup_1, the blue/yellow soup can. "
        "Return ONLY one JSON object with exactly these fields: "
        "target_id (alphabet_soup_1), visibility (visible|occluded|absent|unknown), "
        "bbox_xyxy_norm ([x0,y0,x1,y1] relative to image width/height, or null), "
        "anchor_xy_norm ([x,y] on a visible interior pixel of that object, or null). "
        "If not visible, use null for both geometry fields. "
        "Do not infer 3D position or holding state."
    )
    records = []
    for index, temperature in enumerate([0, 0, 1]):
        body = dict(
            model=MODEL,
            max_tokens=384,
            temperature=temperature,
            chat_template_kwargs={"enable_thinking": False},
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": image_url}},
                    ],
                }
            ],
        )
        record = dict(
            index=index, temperature=temperature, scope="same saved image, node-local HTTP"
        )
        start = time.perf_counter()
        try:
            request = urllib.request.Request(
                "http://127.0.0.1:18829/v1/chat/completions",
                data=json.dumps(body).encode(),
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(request, timeout=150) as response:
                result = json.load(response)
            record.update(http_status=200, response=result)
        except urllib.error.HTTPError as exc:
            record.update(http_status=exc.code, error=exc.read().decode()[:2000])
        except Exception as exc:
            record["error"] = f"{type(exc).__name__}: {exc}"
        record["wall_s"] = time.perf_counter() - start
        records.append(record)
        (out / f"repeat_{index:02}.json").write_text(json.dumps(record, indent=2))
        print(json.dumps(record), flush=True)
    (out / "result.json").write_text(json.dumps({"prompt": prompt, "records": records}, indent=2))
    print("OUTPUT", out, flush=True)


if __name__ == "__main__":
    main()
