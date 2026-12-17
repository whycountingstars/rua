import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).absolute().parents[3]
sys.path.insert(0, str(ROOT / "deployment/local_rua/offline"))
from rgbd_evidence import body_motion, fuse, part_motion, reference_evidence  # noqa: E402
from visual_acceptance_binding import load_frame  # noqa: E402


def read(path):
    return json.loads(path.read_text("utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--groundings", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    package = args.groundings
    plan = read(package / "plan.json")
    groundings = {r["call_id"]: r for r in read(package / "groundings.json")}
    baseline_path = ROOT / "runs/A_repro_20261211_visual_baseline_v2/predictions.json"
    assert sha(baseline_path) == plan["rgb_baseline_predictions_sha256"]
    baseline = {r["call_id"]: r for r in read(baseline_path)}
    old_path = ROOT / "runs/A_visual_acceptance_20261210_predictions_v1/predictions.jsonl"
    assert sha(old_path) == plan["historical_predictions_sha256"]
    old = {r["sample_id"]: r for r in map(json.loads, old_path.read_text().splitlines())}
    data = ROOT / "runs/A_visual_acceptance_20261211_composite_v1"
    save(
        args.out / "plan.json",
        dict(
            source_groundings=str(package),
            grounding_plan_sha256=sha(package / "plan.json"),
            groundings_sha256=sha(package / "groundings.json"),
            thresholds=plan["thresholds"],
            frozen_before_first_scoring=True,
            source_hashes={
                path.name: sha(path)
                for path in [Path(__file__), Path(__file__).with_name("rgbd_evidence.py")]
            },
            inputs_only=True,
            predictions_are_proxies_not_online_acceptance=True,
            comparison_arms=[
                "rgb_only",
                "rgbd_body_proxy",
                "rgbd_body_part_proxy",
                "rgbd_region_guard_proxy",
            ],
        ),
    )
    outputs = []
    total_started = time.monotonic()
    for call in plan["calls"]:
        g = groundings[call["call_id"]]
        loaded = [
            load_frame(data / call["case"], row, expected_sample_id=row["sample_id"])
            for row in call["inputs"]
        ]
        rgbs, geometries = [a[0] for a in loaded], [a[1] for a in loaded]
        times = [row["simulation_time_s"] for row in call["inputs"]]
        predicted = [old[row["sample_id"]] for row in call["inputs"]]
        for row, prediction in zip(call["inputs"], predicted, strict=True):
            assert row["pixel_sha256"] == prediction["pixel_sha256"]
            assert row["step"] == prediction["step"]
        for index, goal in enumerate(call["goals"]):
            base = baseline[call["call_id"]]["goals"][index]
            started = time.monotonic()
            if g["status"] == "ok":
                rows = [frame["goals"][index] for frame in g["frames"]]
                assert all(row["id"] == goal["id"] for row in rows)
                polygons = [row["target_body_polygon"] for row in rows]
                motion = body_motion(rgbs, geometries, polygons, times, plan["thresholds"])
                body_done = time.monotonic()
                part = part_motion(geometries, polygons, predicted, times, plan["thresholds"])
                part_done = time.monotonic()
                references = [
                    reference_evidence(geometry, row, plan["thresholds"])
                    for geometry, row in zip(geometries, rows, strict=True)
                ]
                ref_statuses = [row["status"] for row in references]
                region = dict(
                    status="fail"
                    if "fail" in ref_statuses
                    else "pass"
                    if all(status == "pass" for status in ref_statuses)
                    else "unknown"
                )
            else:
                motion = part = dict(status="unknown", reason="grounding_request_failed")
                region = dict(status="unknown")
                references = []
                body_done = part_done = time.monotonic()
            finished = time.monotonic()
            original = dict(status=base["stationary"])
            outputs.append(
                dict(
                    call_id=call["call_id"],
                    sample_id=call["sample_id"],
                    case=call["case"],
                    goal_id=goal["id"],
                    goal_index=index,
                    rgb_components=base,
                    body_motion=motion,
                    part_motion=part,
                    reference_measurements=references,
                    arms=dict(
                        rgb_only=fuse(base, original),
                        rgbd_body_proxy=fuse(base, motion),
                        rgbd_body_part_proxy=fuse(base, motion, part),
                        rgbd_region_guard_proxy=fuse(base, motion, region),
                    ),
                    cpu_times_s=dict(
                        body=body_done - started,
                        part_increment=part_done - body_done,
                        reference=finished - part_done,
                        total=finished - started,
                    ),
                    support_contact_certified=False,
                    qualified_for_online_control=False,
                )
            )
    save(args.out / "predictions.json", outputs)
    save(
        args.out / "receipt.json",
        dict(
            target_checks=len(outputs),
            cpu_elapsed_s=time.monotonic() - total_started,
            model_calls=0,
            new_simulation_calls=0,
            ground_truth_read=False,
            original_input_manifests_unchanged=all(
                sha(ROOT / k) == v for k, v in plan["input_source_hashes"].items()
            ),
        ),
    )
    for source in [Path(__file__), Path(__file__).with_name("rgbd_evidence.py")]:
        (args.out / source.name).write_bytes(source.read_bytes())
    print(
        json.dumps({"target_checks": len(outputs), "arms": [row["arms"] for row in outputs]}),
        flush=True,
    )


if __name__ == "__main__":
    main()
