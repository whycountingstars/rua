import argparse
import hashlib
import json
import shutil
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).absolute().parents[2]
sys.path.insert(0, str(ROOT / "deployment/hybrid"))
from onnx_locator import OnnxLocator  # noqa: E402

ROUTES = [
    "approach_then_vla",
    "resolve_instance_then_vla",
    "direct_vla",
    "plan_sequence",
    "unsupported_target_fallback",
    "inspect_then_vla",
]
SYSTEM = (
    "Classify the next robot task from the instruction and observed detections. "
    "Return only JSON with route and targets. targets is a list of category names "
    "for objects to move; for a drawer or stove action alone use []. "
    "route must be one of: " + ", ".join(ROUTES) + ". "
    "Use approach_then_vla for a single unambiguous supported visible pick/place; "
    "resolve_instance_then_vla for a spatial reference selecting among same-class objects; "
    "direct_vla for a contact-only drawer/switch action; plan_sequence for multiple actions; "
    "unsupported_target_fallback for a target outside the supported category list; "
    "inspect_then_vla when the instruction requires finding a target inside a drawer. "
    "Detections may miss objects and are not proof of absence, grasping or completion. "
    "Do not invent instance identity or completion. Do not emit coordinates."
)


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")


def model_input(instruction, categories, views, robot):
    return dict(
        instruction=instruction,
        supported_categories=list(categories),
        observations=[
            dict(
                camera=v["camera"],
                pixel_sha256=v["pixel_sha256"],
                detections=[
                    {k: d[k] for k in ("category", "confidence", "bbox_xyxy", "anchor_xy")}
                    for d in v["detections"]
                ],
            )
            for v in views
        ],
        robot_state={k: robot[k] for k in ("eef_pos_world_m", "eef_quat_xyzw", "gripper_qpos")},
    )


def text_payload(value):
    return {
        "instruction": value["instruction"],
        "supported_categories": value["supported_categories"],
        "observations": [
            {"camera": v["camera"], "detections": v["detections"]} for v in value["observations"]
        ],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    frames = args.out / "model_inputs/frames"
    frames.mkdir(parents=True)
    plan = json.loads((args.preflight / "plan.json").read_text(encoding="utf-8"))
    locator = OnnxLocator(
        ROOT / "runs/A_hybrid_20261204_onnx/locator.onnx",
        plan["onnx_sha256"],
        ROOT / "runs/A_hybrid_20261204_ort_deps",
    )
    episodes = json.loads((args.preflight / "results.json").read_text(encoding="utf-8"))
    packets, labels, localization, timings = [], [], [], []
    exposure = []
    old = [
        json.loads(s)
        for s in (ROOT / "runs/A_reliability_20261203_r2_prepared_v2/manifest.jsonl")
        .read_text()
        .splitlines()
    ]
    for case in plan["tasks"]:
        source_counts = Counter(
            (r["source"], r["split"]) for r in old if r["split_group"] == case["split_group"]
        )
        exposure.append(
            dict(
                case_id=case["case_id"],
                source_counts={f"{k[0]}:{k[1]}": v for k, v in source_counts.items()},
                correction="Original dynamic_split tag includes static replay; use source_counts",
            )
        )
    for episode in episodes:
        if episode["status"] != "passed":
            continue
        case = next(c for c in plan["tasks"] if c["case_id"] == episode["case_id"])
        packet_id = f"{episode['case_id']}_s{episode['seed']}"
        source = args.preflight / packet_id
        rows = json.loads((source / "scoring_manifest.json").read_text(encoding="utf-8"))
        views, references = [], []
        robot = None
        for camera in ("agentview", "robot0_eye_in_hand"):
            camera_rows = [r for r in rows if r["input"]["camera"] == camera]
            if not camera_rows:
                raise ValueError("No camera scoring rows")
            metadata = camera_rows[0]["input"]
            rgb = np.asarray(Image.open(source / metadata["image"]).convert("RGB"))
            predicted = locator.observe(rgb, packet_id + "/" + camera, time.monotonic())
            if predicted["pixel_sha256"] != metadata["pixel_sha256"]:
                raise ValueError("RGB/scoring frame binding mismatch")
            timings.append(predicted["model_pipeline_s"])
            detections = [d for d in predicted["detections"] if d["confidence"] >= 0.35]
            view = dict(camera=camera, pixel_sha256=metadata["pixel_sha256"], detections=detections)
            views.append(view)
            geometry = json.loads((source / metadata["geometry"]).read_text(encoding="utf-8"))
            robot = geometry
            stem = metadata["pixel_sha256"]
            if not (frames / (stem + ".png")).exists():
                shutil.copyfile(source / metadata["image"], frames / (stem + ".png"))
                shutil.copyfile(source / metadata["depth"], frames / (stem + "_depth.npz"))
                write(
                    frames / (stem + "_geometry.json"),
                    {
                        k: geometry[k]
                        for k in (
                            "intrinsic_K",
                            "extrinsic_cam2world",
                            "eef_pos_world_m",
                            "eef_quat_xyzw",
                            "gripper_qpos",
                        )
                    },
                )
            references.append(
                dict(
                    camera=camera,
                    rgb=f"frames/{stem}.png",
                    depth=f"frames/{stem}_depth.npz",
                    geometry=f"frames/{stem}_geometry.json",
                    pixel_sha256=stem,
                )
            )
            for row in camera_rows:
                truth = json.loads((source / row["annotation"]).read_text(encoding="utf-8"))
                category = case["objects"].get(truth["target_id"])
                mask = np.load(source / truth["mask"])["mask"]
                candidates = [d for d in detections if d["category"] == category]
                hits = [bool(mask[d["anchor_xy"][1], d["anchor_xy"][0]]) for d in candidates]
                localization.append(
                    dict(
                        packet_id=packet_id,
                        camera=camera,
                        target_id=truth["target_id"],
                        category=category,
                        supported=category in plan["supported_categories"],
                        instruction_target_category=category in case["target_categories"],
                        visible=bool(mask.any()),
                        visible_pixels=int(mask.sum()),
                        candidates=len(candidates),
                        any_anchor_hit=any(hits),
                        unique_candidate_returned=len(candidates) == 1,
                        unique_candidate_hit=len(candidates) == 1 and any(hits),
                    )
                )
        payload = model_input(case["language"], plan["supported_categories"], views, robot)
        packets.append(dict(packet_id=packet_id, model_input=payload, images=references))
        labels.append(
            dict(
                packet_id=packet_id,
                route=case["expected_routing"],
                targets=case["target_categories"],
                suite=case["suite"],
                skill=case["skill"],
            )
        )
    with (args.out / "model_inputs/semantic_inputs.jsonl").open("x", encoding="utf-8") as handle:
        for packet in packets:
            handle.write(json.dumps(packet, ensure_ascii=False) + "\n")
    with (args.out / "model_inputs/text_requests.jsonl").open("x", encoding="utf-8") as handle:
        for packet in packets:
            handle.write(
                json.dumps(
                    dict(
                        packet_id=packet["packet_id"],
                        messages=[
                            dict(role="system", content=SYSTEM),
                            dict(
                                role="user",
                                content=json.dumps(
                                    text_payload(packet["model_input"]), separators=(",", ":")
                                ),
                            ),
                        ],
                    ),
                    ensure_ascii=False,
                )
                + "\n"
            )
    write(args.out / "scoring_semantics.json", labels)
    write(args.out / "scoring_localization.json", localization)
    write(args.out / "history_exposure_audit.json", exposure)
    supported_visible = [r for r in localization if r["supported"] and r["visible"]]
    target_visible = [r for r in supported_visible if r["instruction_target_category"]]
    summary = dict(
        schema="rua.benchmark.preflight.summary.v1",
        packets=len(packets),
        tasks=len(plan["tasks"]),
        passed_resets=sum(e["status"] == "passed" for e in episodes),
        planned_resets=plan["planned_resets"],
        failed_resets=sum(e["status"] != "passed" for e in episodes),
        neutral_actions=sum(e.get("neutral_actions", 0) for e in episodes),
        unique_init_states=len(
            {e["init_state_sha256"] for e in episodes if e["status"] == "passed"}
        ),
        unique_exact_layouts=len({e["layout_sha256"] for e in episodes if e["status"] == "passed"}),
        unique_pixels=len(list(frames.glob("*.png"))),
        localization_supported_visible=dict(
            hits=sum(r["any_anchor_hit"] for r in supported_visible), total=len(supported_visible)
        ),
        localization_target_category_visible=dict(
            hits=sum(r["any_anchor_hit"] for r in target_visible), total=len(target_visible)
        ),
        locator_cpu_s=dict(p50=float(np.median(timings)), p95=float(np.percentile(timings, 95))),
        native_task_episodes_completed=0,
        coder4b_calls=0,
        gpt_calls=0,
        scope=(
            "Initial-frame coverage and protocol only; "
            "category hits do not prove correct task instance"
        ),
        parent_plan_sha256=hashlib.sha256((args.preflight / "plan.json").read_bytes()).hexdigest(),
    )
    write(args.out / "summary.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
