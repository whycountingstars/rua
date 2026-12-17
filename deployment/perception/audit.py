import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from dataset import load_dataset, write_json
from evaluate import evaluate


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Output already exists")
    root, samples = load_dataset(args.manifest)
    oracle, targets, positions, label_counts = [], set(), defaultdict(dict), Counter()
    for sample in samples:
        label = json.loads((root / sample["annotation"]).read_text(encoding="utf-8"))
        targets.add(label["target_id"])
        label_counts[label["visibility"]] += 1
        if "object_body_position_world_m" in label:
            position = np.round(label["object_body_position_world_m"], 6).tobytes()
            key = (sample["split_group"], label["target_id"])
            positions[key][sample["episode_id"]] = hashlib.sha256(position).hexdigest()
        selection = {
            k: label[k] for k in ("target_id", "visibility", "bbox_xyxy_norm", "anchor_xy_norm")
        }
        oracle.append(
            dict(
                sample_id=sample["sample_id"],
                pixel_sha256=sample["input"]["pixel_sha256"],
                selection=selection,
            )
        )
    sanity = evaluate(root, samples, oracle)
    if sanity["semantic_correct_rate"] != 1 or sanity["format_valid_rate"] != 1:
        raise ValueError("Oracle labels do not roundtrip through evaluator")
    split_counts = dict(Counter(s["split"] for s in samples))
    repeated = sum(len(v) > 1 and len(set(v.values())) == 1 for v in positions.values())
    result = dict(
        schema="rua.perception.audit.v1",
        status="passed",
        samples=len(samples),
        unique_images=len({s["input"]["pixel_sha256"] for s in samples}),
        episodes=len({s["episode_id"] for s in samples}),
        task_families=len({s["split_group"] for s in samples}),
        target_names=len(targets),
        visibility_counts=dict(label_counts),
        splits=split_counts,
        oracle_format_valid_rate=sanity["format_valid_rate"],
        oracle_anchor_hit_rate_visible=sanity["anchor_hit_rate_visible"],
        oracle_bbox_iou_mean=sanity["bbox_iou_mean"],
        multiseed_target_groups_with_identical_body_position_rounded_1um=repeated,
        missing_splits=sorted({"train", "validation", "test"} - set(split_counts)),
        training_ready=False,
        limitations=[
            "oracle roundtrip validates data plumbing, not model accuracy",
            "no temporal states/actions, small fixed task suite, no domain randomization",
            "near-duplicate layouts need review beyond exact RGB hashes",
            "separate validation task families required before model selection/training",
        ],
    )
    write_json(args.out, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
