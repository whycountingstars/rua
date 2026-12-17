import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).absolute().parents[2]
OUT = ROOT / "runs/A_official_parts_20261209_v1"
SCORES = {
    "paco_r50": "paco_remote_score.json",
    "paco_r50_local_replay": "paco_local_score.json",
    "paco_predicted_parent_crops": "paco_parentcrop_score.json",
    "partglee_rn50": "partglee_score.json",
    "partglee_rn50_repeat_node204": "partglee_parents_repeat_score.json",
    "partglee_mirror_ensemble": "partglee_mirror_score.json",
    "partglee_task_vocabulary": "partglee_taskvocab_score.json",
    "partglee_task_vocabulary_one_per_predicted_object": "ranked_taskvocab/score.json",
    "partglee_mirror_one_per_predicted_object": "ranked_mirror/score.json",
    "crop_refiner_256_40_epochs": "../A_part_crop_highres_20261209_v1/score.json",
}


def build_summary():
    variants = {}
    for name, file in SCORES.items():
        path = OUT / file
        report = json.loads(path.read_text(encoding="utf-8"))
        point = report["point"]["overall"]
        parent = report["with_predicted_parent"]["overall"]
        variants[name] = {
            "score_path": path.relative_to(ROOT).as_posix(),
            "score_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "images": report["point"]["images"],
            "failed_images": report["point"]["failed_images"],
            "threshold": report["threshold"],
            "parts": point["annotated_parts"],
            "hits": point["hits"],
            "point_recall": point["point_recall"],
            "associated_hits": parent["hits"],
            "associated_recall": parent["point_recall"],
            "adjudicable_precision": point["precision_on_adjudicable_detections"],
            "known_false_positives": point["known_false_positives"],
            "annotation_unknown": point["annotation_unknown_detections"],
            "negative_queries": report["negatives"],
            "by_category": {
                category: {key: value[key] for key in ("hits", "annotated_parts", "point_recall")}
                for category, value in report["point"]["by_category"].items()
            },
            "local_inference_and_postprocess_s": report["point"]["latency_s"],
            "latency_scope": (
                "crop head only; excludes upstream object detection"
                if name.startswith("crop_refiner")
                else "detector and postprocess; excludes candidate selection"
                if "one_per_predicted_object" in name
                else "detector and postprocess"
            ),
            "recall_above_90_percent": point["point_recall"] > 0.9,
            "recall_and_precision_above_90_percent": (
                point["point_recall"] > 0.9 and point["precision_on_adjudicable_detections"] > 0.9
            ),
        }
    return {
        "date": "2026-12-09",
        "schema": "rua.official_part_comparison.v1",
        "scope": (
            "83 PACO validation images / 105 parts; after inspection this is a development set"
        ),
        "pretrained_exposure": (
            "COCO train2017 images; per-image external pretraining exposure not verified"
        ),
        "latency_excludes": ["network", "model_loading", "robot_actions", "input_image_decoding"],
        "all_original_105_positive_instances_retained": True,
        "official_AP_is_not_point_recall": True,
        "variants": variants,
        "goal_achieved": False,
        "deployed_to_robot": False,
    }


if __name__ == "__main__":
    result = build_summary()
    (OUT / "comparison.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    for name, value in result["variants"].items():
        print(
            name,
            f"{value['hits']}/{value['parts']}",
            f"precision={value['adjudicable_precision']:.4f}",
        )
