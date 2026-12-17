import base64
import gzip
import io
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image

ROOT = Path("/home/wangxiaoyu/rua")


def main():
    visual = ROOT / "logs/B_visual_20261203/complete.json"
    deadline = time.monotonic() + 900
    while not visual.exists():
        if time.monotonic() > deadline:
            raise TimeoutError("Visual batch did not complete; no concurrent inference attempted")
        time.sleep(5)
    out = ROOT / "logs/B_performance_20261203"
    out.mkdir(exist_ok=False)
    bundle = json.loads(gzip.decompress((ROOT / "worker_b/visual_bundle.json.gz").read_bytes()))
    url = next(iter(bundle["images"].values()))
    image = Image.open(io.BytesIO(base64.b64decode(url.split(",")[1]))).convert("RGB")
    variants = {}
    for side in (256, 512, 1024):
        buffer = io.BytesIO()
        image.resize((side, side)).save(buffer, format="PNG")
        variants[side] = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()
    specs = [dict(name="text", images=0, side=0, padding=0, budget=16)]
    for side, images in ((256, 1), (512, 1), (1024, 1), (1024, 2)):
        for repeat, budget in enumerate((64, 192)):
            specs.append(
                dict(
                    name=f"image_{side}_{images}_r{repeat}",
                    images=images,
                    side=side,
                    padding=0,
                    budget=budget,
                )
            )
    for padding in (256, 768, 1536, 2200):
        specs.append(
            dict(name=f"text_padding_{padding}", images=0, side=0, padding=padding, budget=16)
        )
    (out / "plan.json").write_text(json.dumps(specs, indent=2))
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for index, spec in enumerate(specs):
        content = [dict(type="text", text="Say only OK. " + "data " * spec["padding"])]
        content += [
            dict(type="image_url", image_url=dict(url=variants[spec["side"]]))
            for _ in range(spec["images"])
        ]
        body = dict(
            model="DAGroup-PKU/PyRUA-Lean-Coder-v0.1-4B",
            messages=[dict(role="user", content=content)],
            max_tokens=spec["budget"],
            temperature=0,
            chat_template_kwargs=dict(enable_thinking=False),
        )
        record = dict(index=index, **spec, usage=None)
        start = time.perf_counter()
        try:
            request = urllib.request.Request(
                "http://127.0.0.1:18839/v1/chat/completions",
                data=json.dumps(body).encode(),
                headers={"Content-Type": "application/json"},
            )
            with opener.open(request, timeout=120) as response:
                payload = json.load(response)
            record.update(http_status=200, response=payload, usage=payload.get("usage"))
        except urllib.error.HTTPError as exc:
            record.update(http_status=exc.code, error=exc.read().decode())
        except Exception as exc:
            record.update(error=f"{type(exc).__name__}: {exc}")
        record["latency_s"] = time.perf_counter() - start
        (out / f"request_{index:02}.json").write_text(json.dumps(record, indent=2))
        print(
            json.dumps({k: record.get(k) for k in ("name", "latency_s", "usage", "error")}),
            flush=True,
        )
        if "out of memory" in record.get("error", "").lower():
            break
    (out / "complete.json").write_text(json.dumps(dict(requests=index + 1)))


if __name__ == "__main__":
    main()
