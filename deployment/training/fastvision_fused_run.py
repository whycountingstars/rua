import argparse
import hashlib
import json
import os
import random
import time
from collections import Counter
from pathlib import Path

import numpy as np
import torch
from fastvision_head import SpatialQueryHead, decode, training_loss
from fastvision_run import score, write
from fused_features import CHECKPOINT, encode, load_model
from transformers import AutoProcessor


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    original = json.loads((args.data / "plan.json").read_text())
    records = {
        s: [json.loads(r) for r in (args.data / (s + ".jsonl")).read_text().splitlines()]
        for s in ("train", "validation", "test")
    }
    seed = 20261203
    torch.manual_seed(seed)
    random.seed(seed)
    np.random.seed(seed)
    torch.set_num_threads(4)
    report = dict(
        status="starting",
        scope="Complete frozen 4B one-prefill hidden states plus learned head",
        full_language_model_loaded=True,
        autoregressive_decode=False,
        deployment_ready=False,
        source_plan=original,
        epochs=30,
        test_used_for_selection=False,
        evaluation_status="Same inspected r1 splits, development paired comparison",
        cuda_visible_devices=os.environ.get("CUDA_VISIBLE_DEVICES"),
    )
    start = time.perf_counter()
    try:
        if not torch.cuda.is_available():
            raise RuntimeError("No CUDA")
        model = load_model(args.out)
        processor = AutoProcessor.from_pretrained(
            CHECKPOINT, local_files_only=True, min_pixels=65536, max_pixels=589824
        )
        cache = {}
        timings = []
        for row in [r for rows in records.values() for r in rows]:
            torch.cuda.synchronize()
            t = time.perf_counter()
            features, query, height, width = encode(
                model, processor, args.data / row["image"], row["query"]
            )
            torch.cuda.synchronize()
            elapsed = time.perf_counter() - t
            cache[row["sample_id"]] = (features, query, height, width)
            timings.append(
                dict(sample_id=row["sample_id"], prefill_pipeline_s=elapsed, grid=[height, width])
            )
            if len(cache) % 20 == 0:
                print(json.dumps(dict(event="fused_features", samples=len(cache))), flush=True)
        write(args.out / "feature_timings.json", timings)
        head = SpatialQueryHead(width=128).cuda()
        optimizer = torch.optim.AdamW(head.parameters(), lr=0.001)
        training = []
        for epoch in range(30):
            head.train()
            order = list(records["train"])
            random.Random(seed + epoch).shuffle(order)
            losses = []
            for row in order:
                features, query, height, width = cache[row["sample_id"]]
                loss = training_loss(head, features, query, row["answer"], height, width)
                if not torch.isfinite(loss):
                    raise RuntimeError("Nonfinite loss")
                optimizer.zero_grad(set_to_none=True)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(head.parameters(), 1.0)
                optimizer.step()
                losses.append(float(loss.detach()))
            training.append(dict(epoch=epoch + 1, loss=float(np.mean(losses))))
            if epoch % 5 == 0:
                print(json.dumps(dict(event="head_train", **training[-1])), flush=True)
        write(args.out / "training.json", training)
        torch.save(
            {k: v.detach().cpu().clone() for k, v in head.state_dict().items()},
            args.out / "head_final.pt",
        )
        head.eval()
        details = []
        with torch.inference_mode():
            for split, rows in records.items():
                for row in rows:
                    features, query, height, width = cache[row["sample_id"]]
                    answer = decode(head, features, query, height, width, row["target_id"])
                    details.append(
                        dict(
                            sample_id=row["sample_id"],
                            split=split,
                            pixel_sha256=row["pixel_sha256"],
                            answer=answer,
                            **score(answer, row, args.data),
                        )
                    )
        with (args.out / "predictions.jsonl").open("w") as handle:
            for row in details:
                handle.write(json.dumps(row) + "\n")
        benchmarks = []
        with torch.inference_mode():
            for row in records["validation"][:12]:
                for repeat in range(3):
                    torch.cuda.synchronize()
                    t = time.perf_counter()
                    features, query, height, width = encode(
                        model, processor, args.data / row["image"], row["query"]
                    )
                    decode(head, features, query, height, width, row["target_id"])
                    torch.cuda.synchronize()
                    benchmarks.append(
                        dict(
                            sample_id=row["sample_id"],
                            repeat=repeat,
                            model_pipeline_s=time.perf_counter() - t,
                        )
                    )
        write(args.out / "latency.json", benchmarks)
        scores = {}
        for split in records:
            rows = [r for r in details if r["split"] == split]
            visible = [r for r in rows if r["truth_visible"]]
            emitted = [r for r in visible if r["output_visible"]]
            scores[split] = dict(
                samples=len(rows),
                visible=len(visible),
                hits=sum(r["anchor_on_target"] for r in visible),
                visible_hit_rate=sum(r["anchor_on_target"] for r in visible) / len(visible),
                visible_output_coverage=len(emitted) / len(visible),
                selective_accuracy=sum(r["anchor_on_target"] for r in emitted) / len(emitted)
                if emitted
                else None,
                semantic_correct=sum(r["semantic_correct"] for r in rows),
                output_counts=dict(Counter(r["answer"]["visibility"] for r in rows)),
            )
        report.update(
            status="completed",
            scores=scores,
            latency_s=dict(
                p50=float(np.percentile([r["model_pipeline_s"] for r in benchmarks], 50)),
                p95=float(np.percentile([r["model_pipeline_s"] for r in benchmarks], 95)),
            ),
            peak_allocated_mib=torch.cuda.max_memory_allocated() / 2**20,
            artifact_sha256=hashlib.sha256((args.out / "head_final.pt").read_bytes()).hexdigest(),
            limitations=[
                "No online robot control or remote network included",
                "R1 evaluation already inspected; not new held-out evidence",
                "Context and head recipe changed; not a single-factor causal study",
                "No temporal-state or native-completion head trained",
            ],
        )
    except Exception as exc:
        report.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        report["wall_s"] = time.perf_counter() - start
        write(args.out / "result.json", report)
        print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
