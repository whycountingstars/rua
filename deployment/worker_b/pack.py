import gzip
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "deployment/perception"))
from predict import build_request  # noqa: E402


def main():
    plan = json.loads((ROOT / "runs/B_plan_20261203/plan.json").read_text(encoding="utf-8"))
    out = ROOT / "runs/B_plan_20261203/visual_bundle.json.gz"
    images, jobs = {}, []
    for temperature in plan["temperatures"]:
        for sample in plan["samples"]:
            body = build_request(Path(plan["dataset"]), sample, temperature=temperature)
            part = body["messages"][0]["content"][1]["image_url"]
            images[sample["input"]["image"]] = part["url"]
            part["url"] = sample["input"]["image"]
            row = dict(
                sample_id=sample["sample_id"],
                pixel_sha256=sample["input"]["pixel_sha256"],
                temperature=temperature,
                body=body,
            )
            jobs.append(row)
    with out.open("xb") as stream:
        stream.write(gzip.compress(json.dumps(dict(images=images, jobs=jobs)).encode()))
    print(out.stat().st_size)


if __name__ == "__main__":
    main()
