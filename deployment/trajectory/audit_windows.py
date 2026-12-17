import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from metrics import evaluate, parse_answer, window_fingerprint
from windows import build_user_content

sys.path.insert(0, str(Path(__file__).absolute().parents[1] / "perception"))
from dataset import read_jsonl, write_json  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle", type=Path, required=True)
    args = parser.parse_args()
    root = args.bundle
    if (root / "audit.json").exists():
        parser.error("Output already exists")
    windows = read_jsonl(root / "manifest.jsonl")
    groups, image_splits, oracle, requests = {}, {}, [], []
    events_by_split = defaultdict(Counter)
    unknown_count = 0
    fingerprints = {}
    for window in windows:
        group, split = window["split_group"], window["split"]
        if groups.setdefault(group, split) != split:
            raise ValueError("Task family leaked across split")
        data = window["input"]
        ids = sorted({f["control_step"] for f in data["frames"]})
        if len(ids) < 2 or len(set(np.diff(ids))) != 1:
            raise ValueError("Model window has nonuniform time spacing")
        for frame in data["frames"]:
            if image_splits.setdefault(frame["pixel_sha256"], split) != split:
                raise ValueError("Identical image leaked across split")
            if frame["control_step"] > data["end_control_step"]:
                raise ValueError("Future frame entered model input")
        label = json.loads((root / window["annotation"]).read_text())
        answer = parse_answer(label["answer"])
        events_by_split[split].update(answer["events"])
        unknown_count += answer["state"] == "unknown"
        observed = build_user_content(window, embed_images=True)
        parts = Counter(row["type"] for row in observed)
        if parts["image_url"] != 6:
            raise ValueError("Expected 3 paired capture timestamps")
        body = json.dumps(observed, allow_nan=False)
        if any(
            forbidden in body
            for forbidden in (
                "native_success",
                "object_position_world_m",
                "normal_force_n",
                "collection_stage",
            )
        ):
            raise ValueError("Privileged fields entered model request")
        digest = window_fingerprint(window)
        fingerprints[window["sample_id"]] = digest
        oracle.append(dict(sample_id=window["sample_id"], input_sha256=digest, answer=answer))
        requests.append(
            dict(
                sample_id=window["sample_id"],
                input_sha256=digest,
                image_parts=parts["image_url"],
                request_chars=len(body),
                real_request_sent=False,
            )
        )
    sanity = evaluate(root, windows, oracle)
    if sanity["state_accuracy"] != 1 or sanity["format_valid_rate"] != 1:
        raise ValueError("Oracle temporal labels failed evaluator roundtrip")
    result = dict(
        status="passed",
        windows=len(windows),
        groups=len(groups),
        unique_frame_pixels=len(image_splits),
        splits=dict(Counter(w["split"] for w in windows)),
        uniformly_sampled_windows=len(windows),
        requests_dry_run=len(requests),
        real_requests_sent=0,
        input_truth_fields_detected=False,
        event_counts_by_split=dict(events_by_split),
        unknown_windows=unknown_count,
        oracle_state_accuracy=sanity["state_accuracy"],
        oracle_events=sanity["events"],
        annotation_quality="heuristics_require_review",
        training_ready=False,
        limitations=[
            "oracle scores are evaluator plumbing checks, not model results",
            "all current trajectories have native success false; task completion not supervised",
            "three BDDL groups and overlapping windows do not establish generalization",
        ],
    )
    write_json(root / "audit.json", result)
    write_json(root / "input_fingerprints.json", fingerprints)
    write_json(root / "oracle_evaluation.json", sanity)
    write_json(root / "requests_dry_run.json", requests)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
