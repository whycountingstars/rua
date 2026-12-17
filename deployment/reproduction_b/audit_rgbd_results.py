import argparse
import hashlib
import importlib.util
import json
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def read(path):
    return json.loads(path.read_bytes())


def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def project(geometry, xy, thresholds):
    xy = np.array(xy, float)
    x, y = np.rint(xy).astype(int)
    radius = thresholds["depth_patch_radius_px"]
    patch = geometry["depth"][y - radius : y + radius + 1, x - radius : x + radius + 1]
    assert patch.shape == (2 * radius + 1, 2 * radius + 1)
    assert np.isfinite(patch).all() and (patch > 0).all()
    assert np.ptp(patch) <= thresholds["max_depth_patch_span_m"]
    ray = np.linalg.inv(geometry["intrinsic"]) @ np.r_[xy, 1] * np.median(patch)
    return (geometry["cam2world"] @ np.r_[ray, 1])[:3]


def motion(points, times, thresholds):
    points = np.array(points)
    if points.ndim == 2:
        points = points[:, None, :]
    displacement = np.array(
        [
            max(np.linalg.norm(points[a, n] - points[b, n]) for a in range(3) for b in range(a))
            for n in range(points.shape[1])
        ]
    )
    speed = np.array(
        [
            max(
                np.linalg.norm(points[a, n] - points[a - 1, n]) / (times[a] - times[a - 1])
                for a in (1, 2)
            )
            for n in range(points.shape[1])
        ]
    )
    d, s = float(np.quantile(displacement, 0.9)), float(np.quantile(speed, 0.9))
    status = (
        "pass"
        if d <= thresholds["max_surface_displacement_m"]
        and s <= thresholds["max_surface_speed_m_s"]
        else "fail"
    )
    return status, d, s


def fuse(base, *statuses):
    values = [base[k] for k in ("identity", "relation", "released")] + list(statuses)
    if values[0] == "unknown":
        return "unknown"
    return "fail" if "fail" in values else "pass" if set(values) == {"pass"} else "unknown"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--measurements", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root, package, out = args.root.resolve(), args.measurements.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    plan = read(package / "plan.json")
    ground = root / plan["source_groundings"]
    ground_plan = read(ground / "plan.json")
    assert sha(ground / "plan.json") == plan["grounding_plan_sha256"]
    assert sha(ground / "groundings.json") == plan["groundings_sha256"]
    thresholds = ground_plan["thresholds"]
    assert thresholds == plan["thresholds"]
    old_package = root / "runs/A_repro_20261211_visual_baseline_v2"
    old_plan = read(old_package / "plan.json")
    old_baseline = {r["call_id"]: r for r in read(old_package / "predictions.json")}
    assert ground_plan["calls"] == old_plan["calls"]
    old_predictions_path = (
        root / "runs/A_visual_acceptance_20261210_predictions_v1/predictions.jsonl"
    )
    assert sha(old_predictions_path) == ground_plan["historical_predictions_sha256"]
    assert sha(old_package / "predictions.json") == ground_plan["rgb_baseline_predictions_sha256"]
    old_predictions = {r["sample_id"]: r for r in rows(old_predictions_path)}
    groundings = {r["call_id"]: r for r in read(ground / "groundings.json")}
    outputs = read(package / "predictions.json")
    a_summary = read(package / "review.json")
    a_geometry = read(package / "geometry_scoring_only.json")
    a_geometry_by_key = {(r["call_id"], r["sample_id"], r["goal_id"]): r for r in a_geometry}
    saved = out / "rgbd_evidence_source.py"
    saved.write_bytes((package / "rgbd_evidence.py").read_bytes())
    assert sha(saved) == plan["source_hashes"]["rgbd_evidence.py"]
    spec = importlib.util.spec_from_file_location("rgbd_frozen_recompute", saved)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    data = root / "runs/A_visual_acceptance_20261211_composite_v1"
    scoring_source = root / "runs/A_visual_acceptance_20261210_v2"
    labels = {
        (r["sample_id"], r["target_id_evaluation_only"]): r
        for r in rows(data / "evaluation_only/composite_checks.jsonl")
    }
    hashes, usage, call_records, independent, geometry_scores = {}, Counter(), [], [], []
    for call_index, call in enumerate(ground_plan["calls"]):
        grounding = groundings[call["call_id"]]
        assert grounding["status"] == "ok"
        response_path = ground / "requests" / f"vision_{call_index + 1:03d}_response.json"
        request_path = response_path.with_name(response_path.name.replace("_response", "_request"))
        response, request = read(response_path), read(request_path)
        assert response["choices"][0]["finish_reason"] == "stop"
        assert (
            json.loads(response["choices"][0]["message"]["content"])["frames"]
            == grounding["frames"]
        )
        assert request["system"] == ground_plan["prompt"]
        assert request["model"] == response["model"] == ground_plan["model"]
        assert json.loads(request["text"]) == dict(goals=call["goals"], frames=[0, 1, 2])
        raw_usage = response["usage"]
        values = dict(
            input_tokens=raw_usage["prompt_tokens"],
            output_tokens=raw_usage["completion_tokens"],
            total_tokens=raw_usage["total_tokens"],
            cached_input_tokens=raw_usage["prompt_tokens_details"]["cached_tokens"],
            reasoning_tokens=raw_usage["completion_tokens_details"]["reasoning_tokens"],
        )
        usage.update(values)
        call_records.append(
            dict(call_id=call["call_id"], usage=values, response_sha256=sha(response_path))
        )
        for path in (request_path, response_path):
            hashes[str(path.relative_to(root))] = sha(path)
        geometries, rgbs = [], []
        for image_file, row in zip(request["images"], call["inputs"], strict=True):
            image_path = request_path.parent / image_file
            rgb = np.array(Image.open(image_path).convert("RGB"))
            assert hashlib.sha256(rgb.tobytes()).hexdigest() == row["pixel_sha256"]
            directory = data / call["case"]
            geo_path = directory / row["geometry"]
            assert sha(geo_path) == row["geometry_sha256"]
            with np.load(geo_path, allow_pickle=False) as archive:
                for key in ("sample_id", "step", "camera", "pixel_sha256"):
                    assert archive[key].item() == row[key]
                geometry = {k: archive[k].copy() for k in ("depth", "intrinsic", "cam2world")}
            assert np.allclose(
                geometry["cam2world"][:3, :3].T @ geometry["cam2world"][:3, :3],
                np.eye(3),
                atol=1e-6,
            )
            rgbs.append(rgb)
            geometries.append(geometry)
            for path in (image_path, geo_path):
                hashes[str(path.relative_to(root))] = sha(path)
        times = [r["simulation_time_s"] for r in call["inputs"]]
        assert all(b > a for a, b in zip(times, times[1:], strict=False))
        prediction_rows = [old_predictions[r["sample_id"]] for r in call["inputs"]]
        for row, prediction in zip(call["inputs"], prediction_rows, strict=True):
            assert (
                prediction["pixel_sha256"] == row["pixel_sha256"]
                and prediction["step"] == row["step"]
            )
        metadata = read(scoring_source / call["case"] / "evaluation_only/metadata.json")
        for goal_index, goal in enumerate(call["goals"]):
            a = next(
                r
                for r in outputs
                if r["call_id"] == call["call_id"] and r["goal_index"] == goal_index
            )
            base = old_baseline[call["call_id"]]["goals"][goal_index]
            assert a["rgb_components"] == base
            annotations = [f["goals"][goal_index] for f in grounding["frames"]]
            polygons = [r["target_body_polygon"] for r in annotations]
            body = module.body_motion(rgbs, geometries, polygons, times, thresholds)
            part = module.part_motion(geometries, polygons, prediction_rows, times, thresholds)
            references = [
                module.reference_evidence(g, r, thresholds)
                for g, r in zip(geometries, annotations, strict=True)
            ]
            assert body == a["body_motion"] and part == a["part_motion"]
            assert references == a["reference_measurements"]
            if body["status"] != "unknown":
                track_world = [
                    [project(g, track[i], thresholds) for track in body["tracked_pixels"]]
                    for i, g in enumerate(geometries)
                ]
                status, displacement, speed = motion(track_world, times, thresholds)
                assert status == body["status"]
                assert np.isclose(displacement, body["displacement_p90_m"])
                assert np.isclose(speed, body["speed_p90_m_s"])
            if part["status"] != "unknown":
                points = [
                    project(g, r["point_xy"], thresholds)
                    for g, r in zip(geometries, part["points"], strict=True)
                ]
                status, displacement, speed = motion(points, times, thresholds)
                assert status == part["status"]
                assert np.isclose(displacement, part["displacement_p90_m"])
                assert np.isclose(speed, part["speed_p90_m_s"])
            rs = [r["status"] for r in references]
            region = "fail" if "fail" in rs else "pass" if set(rs) == {"pass"} else "unknown"
            arms = dict(
                rgb_only=fuse(base, base["stationary"]),
                rgbd_body_proxy=fuse(base, body["status"]),
                rgbd_body_part_proxy=fuse(base, body["status"], part["status"]),
                rgbd_region_guard_proxy=fuse(base, body["status"], region),
            )
            assert arms == a["arms"]
            target = metadata["target_ids"][goal_index]
            truth = labels[(call["sample_id"], target)]["composite_diagnostic"]
            independent.append(
                dict(
                    call_id=call["call_id"],
                    goal_id=goal["id"],
                    target_id=target,
                    truth=truth,
                    arms=arms,
                    body_motion=body,
                    part_motion=part,
                    references=references,
                )
            )
            for i, row in enumerate(call["inputs"]):
                with np.load(
                    scoring_source
                    / call["case"]
                    / f"evaluation_only/f{row['step']:05d}_instances.npz"
                ) as archive:
                    mask = archive["instances"]
                target_mask = mask == metadata["object_index"][target]
                polygon = polygons[i]
                predicted_mask = np.zeros(mask.shape, np.uint8)
                if polygon is not None:
                    cv2.fillPoly(predicted_mask, [np.array(polygon, np.int32)], 1)
                purity = (
                    float(target_mask[predicted_mask.astype(bool)].mean())
                    if predicted_mask.any()
                    else None
                )
                hits = []
                for track in body.get("tracked_pixels", []):
                    x, y = np.rint(track[i]).astype(int)
                    hits.append(bool(target_mask[y, x]) if 0 <= x < 640 and 0 <= y < 640 else False)
                records = part.get("points", [])
                part_hit = None
                if len(records) == 3:
                    x, y = np.rint(records[i]["point_xy"]).astype(int)
                    part_hit = bool(target_mask[y, x]) if 0 <= x < 640 and 0 <= y < 640 else False
                item = dict(
                    call_id=call["call_id"],
                    sample_id=row["sample_id"],
                    goal_id=goal["id"],
                    polygon_target_purity=purity,
                    tracked_points=len(hits),
                    tracked_points_on_target=sum(hits),
                    handle_point_on_target_body=part_hit,
                )
                ref = a_geometry_by_key[(call["call_id"], row["sample_id"], goal["id"])]
                for key, value in item.items():
                    assert value == ref[key], (key, value, ref[key])
                geometry_scores.append(item)
    assert len(independent) == 10 and len(geometry_scores) == 30
    metrics = {}
    for arm in plan["comparison_arms"]:
        counts = Counter(r["arms"][arm] for r in independent)
        positive = [r for r in independent if r["truth"]["status"] == "pass"]
        negative = [r for r in independent if r["truth"]["status"] == "fail"]
        result = dict(
            total=10,
            counts={k: counts[k] for k in ("pass", "fail", "unknown")},
            coverage=(counts["pass"] + counts["fail"]) / 10,
            truth_positive=len(positive),
            truth_negative=len(negative),
            false_pass=sum(r["arms"][arm] == "pass" for r in negative),
            true_pass=sum(r["arms"][arm] == "pass" for r in positive),
            positive_recall_including_unknown=sum(r["arms"][arm] == "pass" for r in positive)
            / len(positive),
            false_negative=sum(r["arms"][arm] == "fail" for r in positive),
            unknown_positive=sum(r["arms"][arm] == "unknown" for r in positive),
        )
        assert result == a_summary["metrics"][arm]
        metrics[arm] = result
    ledger = rows(ground / "model_wait.jsonl")
    assert len(ledger) == 8
    wait = sum(r["finished_s"] - r["submitted_s"] for r in ledger)
    assert dict(usage) == a_summary["grounding_usage"]
    assert np.isclose(wait, a_summary["grounding_model_wait_s"])
    previous = read(old_package / "review.json")
    cumulative_usage = {k: v + previous["token_usage"][k] for k, v in usage.items()}
    assert cumulative_usage == a_summary["cumulative_tokens"]
    bounds = [value + wait for value in previous["all_eight_model_wait_bounds_s"]]
    assert np.allclose(bounds, a_summary["cumulative_wait_bounds_s"])
    assert a_summary["cumulative_model_wait_exact_s"] is None
    geometry_summary = dict(
        frame_goal_checks=30,
        polygons_available=sum(r["polygon_target_purity"] is not None for r in geometry_scores),
        polygons_purity_at_least_90pct=sum(
            r["polygon_target_purity"] is not None and r["polygon_target_purity"] >= 0.9
            for r in geometry_scores
        ),
        tracked_points=sum(r["tracked_points"] for r in geometry_scores),
        tracked_points_on_target=sum(r["tracked_points_on_target"] for r in geometry_scores),
        handles_available=sum(
            r["handle_point_on_target_body"] is not None for r in geometry_scores
        ),
        handles_on_target_body=sum(
            r["handle_point_on_target_body"] is True for r in geometry_scores
        ),
    )
    assert geometry_summary == a_summary["grounding_geometry"]
    for directory in (ground, package):
        for path in directory.iterdir():
            if path.is_file():
                hashes[str(path.relative_to(root))] = sha(path)
    save(
        out / "review.json",
        dict(
            measurement_package=str(package),
            evidence_source_sha256=sha(saved),
            metrics=metrics,
            geometry=geometry_summary,
            grounding_usage=dict(usage),
            grounding_wait_s=wait,
            cumulative_usage=cumulative_usage,
            cumulative_wait_bounds_s=bounds,
            cumulative_exact_wait_s=None,
            all_frozen_measurements_reproduced=True,
            independent_projection_and_quantiles_match=True,
            independent_scoring_and_usage_match=True,
            model_calls=0,
            simulation_calls=0,
            gpu_calls=0,
            caveat=(
                "Frozen A optical-flow routine reproduced; B independently computes "
                "geometry, statuses, ownership and costs."
            ),
        ),
    )
    save(out / "independent_checks.json", independent)
    save(out / "geometry_review.json", geometry_scores)
    save(out / "request_usage.json", call_records)
    save(out / "source_hashes.json", hashes)
    print(
        json.dumps(
            dict(
                metrics=metrics,
                geometry=geometry_summary,
                added_tokens=usage["total_tokens"],
                cumulative_tokens=cumulative_usage["total_tokens"],
                wait=wait,
            )
        )
    )


if __name__ == "__main__":
    main()
