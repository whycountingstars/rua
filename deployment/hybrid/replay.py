import argparse
import hashlib
import json
import sys
from collections import Counter
from dataclasses import asdict
from pathlib import Path

import numpy as np
from occlusion import projected_gripper_overlap
from routing import HandoffRouter, Observation, RoutingConfig

DEPLOYMENT = Path(__file__).absolute().parents[1]
sys.path.insert(0, str(DEPLOYMENT / "perception"))
from segmentation_locator import TargetQuery, resolve_detection  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepared", type=Path, required=True)
    parser.add_argument("--collection", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    rows = [json.loads(s) for s in (args.prepared / "manifest.jsonl").read_text().splitlines()]
    rows = [
        r
        for r in rows
        if r["camera"] == "agentview"
        and r.get("mode", "native") == "native"
        and r["split"] == "test"
    ]
    predictions = {
        p["frame_id"]: p for p in map(json.loads, args.predictions.read_text().splitlines())
    }
    collection = json.loads((args.collection / "collection.json").read_text())
    sources = {}
    for record in collection:
        root = Path(record["run"])
        config = json.loads((root / "config.json").read_text())
        target = config["target"]
        for line in (root / "manifest.jsonl").read_text().splitlines():
            sample = json.loads(line)
            if sample["input"]["camera"] != "agentview" or sample["input"]["target_id"] != target:
                continue
            stem = root.name + "__" + Path(sample["input"]["image"]).stem
            sources[stem] = (root, sample, target)
    configs = RoutingConfig()
    (args.out / "plan.json").write_text(
        json.dumps(
            dict(
                config=asdict(configs),
                source_predictions_sha256=hashlib.sha256(args.predictions.read_bytes()).hexdigest(),
                simulation_clock_replay=True,
                actual_vla_calls=0,
                actual_control_actions=0,
                scope=(
                    "Offline routing on frozen real model predictions; "
                    "scripted trajectory, no closed-loop success"
                ),
            ),
            indent=2,
        )
    )
    routers, episodes, decisions, scored = {}, {}, [], []
    for row in sorted(rows, key=lambda r: (r["split_group"], r["frame_step"])):
        frame_id = row["frame_id"]
        stem = frame_id.removesuffix("__native")
        root, sample, target = sources[stem]
        metadata = sample["input"]
        geometry = json.loads((root / metadata["geometry"]).read_text())
        depth = np.load(root / metadata["depth"], allow_pickle=False)["depth_m"]
        if predictions[frame_id]["image_sha256"] != row["image_sha256"]:
            raise ValueError("Prediction frame binding changed")
        if (
            hashlib.sha256((args.prepared / row["image"]).read_bytes()).hexdigest()
            != row["image_sha256"]
        ):
            raise ValueError("Replay RGB changed")
        query = TargetQuery(target, target.rsplit("_", 1)[0])
        chosen = resolve_detection(
            predictions[frame_id]["detections"], query, configs.min_confidence
        )
        router = routers.setdefault(
            row["split_group"], HandoffRouter(row["split_group"], target, configs)
        )
        episodes.setdefault(row["split_group"], dict(target=target, handoff=None))
        eef = geometry["eef_pos_world_m"]
        point = None
        if chosen is not None:
            x, y = chosen["anchor_xy"]
            z = float(depth[y, x])
            if np.isfinite(z) and z > 0:
                ray = np.linalg.solve(np.asarray(geometry["intrinsic_K"]), [x, y, 1]) * z
                point = (np.asarray(geometry["extrinsic_cam2world"]) @ np.r_[ray, 1])[:3]
        evidence = dict(arm_overlap=False, evidence="none")
        if router.last_seen is not None:
            evidence = projected_gripper_overlap(
                router.last_seen.surface_world_m,
                eef,
                geometry["intrinsic_K"],
                geometry["extrinsic_cam2world"],
                row["width"],
                row["height"],
            )
        time_s = metadata["simulation_time_s"]
        obs = Observation(
            row["split_group"],
            row["frame_step"],
            target,
            time_s,
            time_s,
            tuple(eef),
            None if point is None else tuple(point),
            0 if chosen is None else chosen["confidence"],
            point is not None,
            chosen is not None,
            pixel_sha256=row["pixel_sha256"],
            arm_overlap=evidence["arm_overlap"],
            occlusion_evidence=evidence["evidence"],
        )
        decision = router.update(obs)
        decisions.append(dict(**decision, prepared_frame_id=frame_id, simulation_time_s=time_s))
        annotation = json.loads((root / sample["annotation"]).read_text())
        primary = next(i for i in row["instances"] if i["target"] == target)
        truth = np.load(args.prepared / row["mask"], allow_pickle=False)["instance_map"]
        hit = (
            chosen is not None
            and truth[chosen["anchor_xy"][1], chosen["anchor_xy"][0]] == primary["mask_id"]
        )
        scored.append(
            dict(
                frame_id=frame_id,
                stage=decision["stage"],
                visible=primary["visible_pixels"] > 0,
                visible_pixels=primary["visible_pixels"],
                hit=bool(hit),
                before_vla=decision["stage"] != "VLA_ACTIVE",
                handoff=decision["request_vla"],
            )
        )
        if decision["request_vla"]:
            object_xyz = annotation["object_body_position_world_m"]
            error = np.asarray(eef) - object_xyz
            episodes[row["split_group"]]["handoff"] = dict(
                frame=frame_id,
                reason=decision["reason"],
                evidence=decision["occlusion_evidence"],
                hit=bool(hit),
                truth_xy_distance_m=float(np.linalg.norm(error[:2])),
                truth_height_m=float(error[2]),
                surface_visible=primary["visible_pixels"] > 0,
            )
            router.agent_started_vla(decision["request_id"], time_s)
    pre = [r for r in scored if r["before_vla"] and r["visible"]]
    summary = dict(
        episodes=episodes,
        decisions=len(decisions),
        reasons=dict(Counter(d["reason"] for d in decisions)),
        prehandoff_visible=len(pre),
        prehandoff_hits=sum(r["hit"] for r in pre),
        prehandoff_hit_rate=sum(r["hit"] for r in pre) / len(pre) if pre else None,
        handoff_episodes=sum(e["handoff"] is not None for e in episodes.values()),
        posthandoff_frames_not_in_locator_metric=sum(not r["before_vla"] for r in scored),
        native_success_evaluated=False,
        actual_vla_calls=0,
        actual_control_actions=0,
        truth_used_in_router=False,
        clock="source simulation time; model completion latency not replayed",
    )
    (args.out / "decisions.jsonl").write_text("".join(json.dumps(d) + "\n" for d in decisions))
    (args.out / "scores.json").write_text(json.dumps(scored, indent=2))
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
