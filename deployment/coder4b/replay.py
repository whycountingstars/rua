"""Replay fixed real images; assess repeatability without simulation action rights."""

import argparse
import base64
import json
import statistics
import time
from datetime import datetime
from pathlib import Path

import httpx
import numpy as np
from observation import FrameKey, receipt, validate_selection

ROOT = Path(__file__).resolve().parents[2]
MODEL = "DAGroup-PKU/PyRUA-Lean-Coder-v0.1-4B"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:18829/v1")
    parser.add_argument("--run", default="episode_20261201_192117")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--temperature", type=float, default=0)
    parser.add_argument("--frame", type=int, default=0)
    parser.add_argument("--target-id", default="alphabet_soup_1")
    parser.add_argument("--description", default="the blue/yellow soup can")
    args = parser.parse_args()
    source = ROOT / "runs" / args.run
    out = ROOT / "runs" / ("coder_replay_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
    out.mkdir(parents=True)
    image = source / "agentview_high.png" / f"{args.frame:02}.png"
    image_url = "data:image/png;base64," + base64.b64encode(image.read_bytes()).decode()
    prompt = (
        f"Locate {args.target_id}, {args.description}. "
        "Return ONLY one JSON object with exactly these fields: "
        f"target_id ({args.target_id}), visibility (visible|occluded|absent|unknown), "
        "bbox_xyxy_norm ([x0,y0,x1,y1] relative to image width/height, or null), "
        "anchor_xy_norm ([x,y] on a visible interior pixel of that object, or null). "
        "If not visible, use null for both geometry fields. "
        "Do not infer 3D position or holding state."
    )
    request = dict(
        model=MODEL,
        max_tokens=384,
        temperature=args.temperature,
        frame=args.frame,
        target_id=args.target_id,
        description=args.description,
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
    (out / "config.json").write_text(
        json.dumps(
            dict(
                source=str(source),
                image=str(image),
                prompt=prompt,
                repeats=args.repeats,
                temperature=args.temperature,
            ),
            indent=2,
        )
    )
    steps = json.loads((source / "states.json").read_text())["steps"]
    state = next(s["state"] for s in steps if s["step_idx"] == args.frame)
    points = np.load(source / "agentview_world_high.npz" / f"{args.frame:02}.npz")["array"]
    frame = FrameKey(args.run, args.frame, "agentview")
    records = []
    with httpx.Client(
        timeout=240, trust_env=False, limits=httpx.Limits(max_keepalive_connections=0)
    ) as client:
        for index in range(args.repeats):
            start = time.perf_counter()
            record = {"repeat": index, "valid": False}
            try:
                response = client.post(args.base_url + "/chat/completions", json=request)
                record.update(http_status=response.status_code, response=response.json())
                response.raise_for_status()
                payload = response.json()
                if payload["choices"][0]["finish_reason"] == "length":
                    raise ValueError("Generation truncated")
                text = payload["choices"][0]["message"]["content"].strip()
                if text.startswith("```"):
                    text = "\n".join(text.splitlines()[1:-1])
                selection = json.loads(text)
                validate_selection(selection)
                if selection["target_id"] != args.target_id:
                    raise ValueError("Target identity contract mismatch")
                record.update(
                    valid=True,
                    selection=selection,
                    receipt=receipt(
                        selection,
                        frame,
                        points,
                        state["robot0_eef_pos"],
                        state["robot0_eef_quat"],
                        current_frame=frame,
                    ),
                )
                if selection["visibility"] == "visible":
                    from PIL import Image, ImageDraw

                    annotated = Image.open(image).convert("RGB")
                    draw = ImageDraw.Draw(annotated)
                    width, height = annotated.size
                    x0, y0, x1, y1 = selection["bbox_xyxy_norm"]
                    x, y = selection["anchor_xy_norm"]
                    draw.rectangle(
                        (
                            round(x0 * (width - 1)),
                            round(y0 * (height - 1)),
                            round(x1 * (width - 1)),
                            round(y1 * (height - 1)),
                        ),
                        outline="red",
                        width=3,
                    )
                    col, row = round(x * (width - 1)), round(y * (height - 1))
                    draw.ellipse(
                        (col - 5, row - 5, col + 5, row + 5),
                        fill="yellow",
                        outline="black",
                        width=1,
                    )
                    annotated.save(out / f"repeat_{index:02}_selection.png")
            except Exception as exc:
                record["error"] = f"{type(exc).__name__}: {exc}"
            record["wall_s"] = time.perf_counter() - start
            records.append(record)
            (out / f"repeat_{index:02}.json").write_text(
                json.dumps(record, ensure_ascii=False, indent=2)
            )
            print(
                json.dumps(
                    {k: record.get(k) for k in ("repeat", "valid", "wall_s", "error", "selection")},
                    ensure_ascii=False,
                ),
                flush=True,
            )
    anchors = [
        r["selection"]["anchor_xy_norm"]
        for r in records
        if r["valid"] and r["selection"]["visibility"] == "visible"
    ]
    report = dict(
        scope=(
            "Single saved scene, repeatability only; "
            "not identity accuracy, task success or end-to-end savings"
        ),
        repeats=len(records),
        valid=sum(r["valid"] for r in records),
        latency_p50_s=statistics.median(r["wall_s"] for r in records),
        anchor_std_norm=np.std(anchors, axis=0).tolist() if anchors else None,
        records=[
            {k: r.get(k) for k in ("repeat", "valid", "wall_s", "error", "selection")}
            for r in records
        ],
    )
    (out / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print("OUTPUT", out)


if __name__ == "__main__":
    main()
