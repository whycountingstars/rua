import argparse
import base64
import io
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "deployment/perception"))
from predict import build_request  # noqa: E402

URL = "http://127.0.0.1:18839/v1/chat/completions"
MODEL = "DAGroup-PKU/PyRUA-Lean-Coder-v0.1-4B"


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def request(client, body, metadata):
    record = dict(metadata, started_utc=datetime.now(timezone.utc).isoformat(), usage=None)
    start = time.perf_counter()
    try:
        response = client.post(URL, json=body)
        record.update(http_status=response.status_code, response=response.json())
        response.raise_for_status()
        record["usage"] = record["response"].get("usage")
        record["selection"] = record["response"]["choices"][0]["message"].get("content")
        record["error_category"] = None
    except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
        record["error"] = f"{type(exc).__name__}: {exc}"
        payload = json.dumps(record.get("response", {})).lower()
        record["error_category"] = (
            "oom"
            if "out of memory" in payload
            else "guard"
            if record.get("http_status") == 400
            else "timeout"
            if isinstance(exc, httpx.TimeoutException)
            else "network"
            if isinstance(exc, httpx.TransportError)
            else "http_or_format"
        )
    record["latency_s"] = time.perf_counter() - start
    return record


def performance(client, out, plan):
    source = Path(plan["dataset"]) / plan["samples"][0]["input"]["image"]
    variants = {}
    with Image.open(source) as image:
        for side in (256, 512, 1024):
            buffer = io.BytesIO()
            image.convert("RGB").resize((side, side)).save(buffer, format="PNG")
            variants[side] = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()
    specs = [
        dict(name="text_cold", images=0, side=0, padding=0, budget=16),
        dict(name="text_hot", images=0, side=0, padding=0, budget=16),
    ]
    for side, images in ((256, 1), (512, 1), (1024, 1), (1024, 2)):
        for repeat in range(2):
            specs.append(
                dict(
                    name=f"image_{side}_{images}_r{repeat}",
                    images=images,
                    side=side,
                    padding=0,
                    budget=64 if repeat == 0 else 192,
                )
            )
    for padding in (256, 768, 1536, 2200):
        specs.append(
            dict(name=f"text_padding_{padding}", images=0, side=0, padding=padding, budget=16)
        )
    write(out / "plan.json", specs)
    records = []
    for index, spec in enumerate(specs):
        text = "Say only OK. " + "data " * spec["padding"]
        content = [dict(type="text", text=text)]
        content += [
            dict(type="image_url", image_url=dict(url=variants[spec["side"]]))
            for _ in range(spec["images"])
        ]
        body = dict(
            model=MODEL,
            messages=[dict(role="user", content=content)],
            max_tokens=spec["budget"],
            temperature=0,
            chat_template_kwargs=dict(enable_thinking=False),
        )
        record = request(client, body, dict(index=index, **spec))
        records.append(record)
        write(out / f"request_{index:02}.json", record)
        print(
            json.dumps(
                {k: record.get(k) for k in ("name", "latency_s", "usage", "error_category")}
            ),
            flush=True,
        )
        if record.get("error_category") in {"oom", "network", "timeout"}:
            break
    write(
        out / "result.json",
        dict(
            records=records,
            total_requests=len(records),
            usage_missing=sum(r["usage"] is None for r in records),
        ),
    )


def visual(client, out, plan):
    records = []
    for temperature in plan["temperatures"]:
        target = out / f"temperature_{temperature}"
        target.mkdir()
        predictions = []
        for sample in plan["samples"]:
            body = build_request(Path(plan["dataset"]), sample, MODEL, temperature)
            record = request(
                client,
                body,
                dict(
                    sample_id=sample["sample_id"],
                    pixel_sha256=sample["input"]["pixel_sha256"],
                    temperature=temperature,
                    model=MODEL,
                ),
            )
            predictions.append(record)
            records.append(record)
            with (target / "predictions.jsonl").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
            print(
                json.dumps(
                    {
                        k: record.get(k)
                        for k in ("sample_id", "temperature", "latency_s", "error_category")
                    }
                ),
                flush=True,
            )
        write(target / "result.json", dict(requests=len(predictions), annotations_read=False))
    latencies = [r["latency_s"] for r in records]
    write(
        out / "result.json",
        dict(
            total_requests=len(records),
            usage_missing=sum(r["usage"] is None for r in records),
            latency_s=dict(
                p50=float(np.percentile(latencies, 50)), p95=float(np.percentile(latencies, 95))
            ),
            total_wall_s=sum(latencies),
            annotations_read=False,
        ),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["performance", "visual"])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    plan = json.loads((ROOT / "runs/B_plan_20261203/plan.json").read_text(encoding="utf-8"))
    with httpx.Client(trust_env=False, timeout=120) as client:
        health = client.get("http://127.0.0.1:18839/health")
        health.raise_for_status()
        write(args.out / "health.json", health.json())
        (performance if args.mode == "performance" else visual)(client, args.out, plan)


if __name__ == "__main__":
    main()
