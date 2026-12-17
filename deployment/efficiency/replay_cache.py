import argparse
import hashlib
import json
import sys
from pathlib import Path

from accounting import summarize_attempts
from frame_cache import FrameCache

ROOT = Path(__file__).absolute().parents[2]
sys.path.insert(0, str(ROOT / "deployment/perception"))
from evaluate import evaluate  # noqa: E402
from predict import build_prompt  # noqa: E402


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=10)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("Positive repeats required")
    args.out.mkdir(parents=True, exist_ok=False)
    data = ROOT / "runs/perception_snapshots_20261203_v3"
    source = ROOT / "runs/B_visual_20261203/predictions.jsonl"
    predictions = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines()]
    predictions = [r for r in predictions if r["temperature"] == 0]
    manifest = {
        r["sample_id"]: r
        for r in [
            json.loads(line)
            for line in (data / "manifest.jsonl").read_text(encoding="utf-8").splitlines()
        ]
    }
    cache = FrameCache()
    baseline, cached, outputs = [], [], []
    for prediction in predictions:
        sample = manifest[prediction["sample_id"]]
        item = sample["input"]
        geometry = json.loads((data / item["geometry"]).read_text())
        robot = {key: geometry[key] for key in ("eef_pos_world_m", "eef_quat_xyzw", "gripper_qpos")}
        frame = dict(
            episode_id=sample["episode_id"],
            camera=item["camera"],
            frame_id=item["frame_id"],
            pixel_sha256=item["pixel_sha256"],
            geometry_sha256=sha(data / item["geometry"]),
            robot_state_sha256=hashlib.sha256(
                json.dumps(robot, sort_keys=True).encode()
            ).hexdigest(),
        )
        request = dict(
            target_id=item["target_id"],
            temperature=0,
            model_revision="0f8014190d645392e9da2859f087e7b200849935",
            prompt=build_prompt(item),
            image_order="text_image",
        )
        for index in range(args.repeats):
            response, receipt = cache.query(frame, request, lambda p=prediction: p)
            if response["selection"] != prediction["selection"]:
                raise ValueError("Cache changed model output")
            attempt = dict(
                attempt_id=f"{sample['sample_id']}-{index}", model="4b", usage=prediction["usage"]
            )
            baseline.append(attempt)
            if receipt["model_request_sent"]:
                cached.append(attempt)
            if index == 0:
                outputs.append(response)
    samples = [manifest[p["sample_id"]] for p in outputs]
    scoring = evaluate(data, samples, outputs)
    left, right = summarize_attempts(baseline), summarize_attempts(cached)
    report = dict(
        scope="Synthetic duplicate-request replay of frozen real outputs, no model calls",
        source=str(source),
        source_sha256=sha(source),
        repeats=args.repeats,
        unique_queries=len(predictions),
        cache_hits=cache.hits,
        cache_misses=cache.misses,
        hypothetical_no_cache=left,
        hypothetical_cached=right,
        hypothetical_token_ratio=right["total_tokens"] / left["total_tokens"],
        unchanged_unique_query_anchor_hit_rate=scoring["anchor_hit_rate_visible"],
        unchanged_unique_query_format_rate=scoring["format_valid_rate"],
        actual_model_requests=0,
        actual_tokens_saved_measured=False,
        end_to_end_target_achieved=False,
        limitations=[
            "Ten identical reads deliberately constructed, not measured live demand",
            "Only exact frame/robot/calibration/prompt/model identity may reuse",
            "Wrong perception also remains wrong; no success-rate gain",
            "No motion frames, completion classifier or large-planner savings",
        ],
    )
    (args.out / "summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                k: report[k]
                for k in (
                    "cache_hits",
                    "cache_misses",
                    "hypothetical_token_ratio",
                    "unchanged_unique_query_anchor_hit_rate",
                    "actual_model_requests",
                    "end_to_end_target_achieved",
                )
            }
        )
    )


if __name__ == "__main__":
    main()
