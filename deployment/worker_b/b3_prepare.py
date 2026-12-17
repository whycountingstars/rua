import gzip
import hashlib
import json
from pathlib import Path

from b3_protocol import compact_prompt

ROOT = Path(__file__).resolve().parents[2]


def main():
    prior = ROOT / "runs/B_plan_20261203/plan.json"
    source = json.loads(prior.read_text())
    bundle = json.loads(
        gzip.decompress((ROOT / "runs/B_plan_20261203/visual_bundle.json.gz").read_bytes())
    )
    jobs = [j for j in bundle["jobs"] if j["temperature"] == 0]
    output = []
    inputs = {s["sample_id"]: s["input"] for s in source["samples"]}
    for index, job in enumerate(jobs):
        import copy

        full = copy.deepcopy(job["body"])
        compact = copy.deepcopy(job["body"])
        compact["messages"][0]["content"][0]["text"] = compact_prompt(inputs[job["sample_id"]])
        compact["max_tokens"] = 32
        pair = ["full", "compact"] if index % 2 == 0 else ["compact", "full"]
        for condition in pair:
            output.append(
                dict(
                    sample_id=job["sample_id"],
                    pixel_sha256=job["pixel_sha256"],
                    condition=condition,
                    body=full if condition == "full" else compact,
                )
            )
    out = ROOT / "runs/B3_plan_20261203"
    out.mkdir(exist_ok=False)
    plan = dict(
        schema="rua.worker_b.latency_protocol.v1",
        dataset=source["dataset"],
        samples=source["samples"],
        source_plan_sha256=hashlib.sha256(prior.read_bytes()).hexdigest(),
        image_pixels="same immutable 1024 RGB; processor min65536/max589824",
        temperature=0,
        model_revision="0f8014190d645392e9da2859f087e7b200849935",
        trials=48,
        order="counterbalanced per consecutive query; full then compact on even index",
        protocols=dict(
            full="existing strict four-field JSON max192", compact="exact V x y/A/U max32; no box"
        ),
        scoring=(
            "same original mask anchor hit/absent/unknown; "
            "compact never invents bbox/verified identity"
        ),
        metric_scope="node-local instrumented synchronous inference; no robot control/planner HTTP",
        timing=("CPU image/processor, transfer, first token, decode gaps, text decode, total"),
        labels_known_from_prior_work=True,
        output_tuning=False,
        instrumentation_check="3 paired text decode probes with and without streamer, same tokens",
        end_to_end_latency_target_proven=False,
    )
    (out / "plan.json").write_text(json.dumps(plan, indent=2))
    raw = json.dumps(dict(images=bundle["images"], jobs=output, plan=plan)).encode()
    (out / "payload.json.gz").write_bytes(gzip.compress(raw))
    print(
        json.dumps(
            dict(
                queries=len(jobs),
                requests=len(output),
                bundle_bytes=(out / "payload.json.gz").stat().st_size,
            )
        )
    )


if __name__ == "__main__":
    main()
