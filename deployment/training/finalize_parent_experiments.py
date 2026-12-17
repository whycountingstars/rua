import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).absolute().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "runs/A_part_preview_deps_20261209")]
from deployment.training.score_point_pipeline import score  # noqa: E402


def sha(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def read(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line]


def hit_ids(report):
    return {
        d["part_annotation_id"]
        for case in report["point"]["cases"]
        for d in case["detections"]
        if d["disposition"] == "hit"
    }


def main():
    results, paired = {}, {}
    previous_pixels = set()
    for file in (
        "runs/B_part_expanded_20261209_v1/manifest.json",
        "runs/B_paco_parts_20261209_v1/manifest.json",
        "runs/B_paco_parts_20261209_v2/manifest.json",
        "runs/B_official_parts_20261209_v1/new_eval_v1/manifest.json",
    ):
        previous_pixels.update(
            row["pixel_sha256"]
            for row in json.loads((ROOT / file).read_bytes())["images"]
            if row.get("pixel_sha256")
        )
    for version in (1, 2, 3, 4, 5):
        folder = ROOT / f"runs/A_part_official_test_20261209_v{version}"
        manifest = json.loads((folder / "manifest.json").read_bytes())
        pixels = {row["pixel_sha256"] for row in manifest["images"]}
        assert not previous_pixels.intersection(pixels)
        assert len(pixels) == len(manifest["images"])
        previous_pixels.update(pixels)
        if version < 3:
            continue
        if version == 3:
            parent, names = (
                "A_parent_resolution_20261209_v1",
                ("test_v3_baseline", "test_v3_selected"),
            )
        elif version == 4:
            parent, names = "A_parent_model_m_20261209_v1", ("test_v4_baseline", "test_v4_selected")
        else:
            parent, names = "A_part_m_refiner_20261209_v1", ("test_v5_previous", "test_v5_new")
        reports = []
        for name in names:
            run = ROOT / "runs" / parent / name
            predictions = read(run / "predictions.jsonl")
            attempts = read(run / "attempts.jsonl")
            actual = score(manifest, "test", predictions, attempts)
            saved = json.loads((run / "score.json").read_bytes())
            for key in ("point", "with_predicted_parent", "negatives", "first_point_query"):
                assert actual[key] == saved[key], (name, key)
            assert saved["sha256"]["manifest"] == sha(folder / "manifest.json")
            assert saved["sha256"]["predictions"] == sha(run / "predictions.jsonl")
            assert saved["sha256"]["attempts"] == sha(run / "attempts.jsonl")
            assert all(row["status"] == "ok" for row in attempts)
            plan = json.loads((run / "plan.json").read_bytes())
            assert sha(run / "source.py") == plan["source_sha256"]
            results[name] = dict(
                overall=actual["point"]["overall"],
                by_category=actual["point"]["by_category"],
                associated=actual["with_predicted_parent"]["overall"],
                first_point_query=actual["first_point_query"],
                negatives=actual["negatives"],
                latency_s=actual["point"]["latency_s"],
                images=len(attempts),
                score_sha256=sha(run / "score.json"),
            )
            reports.append(actual)
        a, b = [hit_ids(report) for report in reports]
        paired[f"test_v{version}"] = dict(
            retained=len(a & b),
            added=len(b - a),
            lost=len(a - b),
            added_ids=sorted(b - a),
            lost_ids=sorted(a - b),
        )
    train = ROOT / "runs/A_part_m_refiner_20261209_v1"
    epochs = read(train / "epochs.jsonl")
    assert [row["epoch"] for row in epochs] == list(range(1, 21))
    train_plan = json.loads((train / "plan.json").read_bytes())
    assert sha(train / "source.py") == train_plan["source_sha256"]
    assert sha(train / "base_source.py") == train_plan["base_source_sha256"]
    calibration = json.loads((train / "calibration/result.json").read_bytes())
    assert calibration["checkpoint_sha256"] == sha(train / "best.pt")
    output = dict(
        date="2026-12-09",
        schema="rua.parent_pipeline_optimization.v1",
        results=results,
        paired=paired,
        parent_choice=json.loads(
            (ROOT / "runs/A_parent_candidates_20261209_v1/global_selection.json").read_bytes()
        )["selected"],
        new_training=dict(
            epochs=len(epochs),
            elapsed_s=epochs[-1]["elapsed_s"],
            checkpoint_sha256=sha(train / "best.pt"),
            selected_threshold=calibration["selected"],
        ),
        new_refiner_adopted=False,
        candidate_for_further_experiments=(
            "YOLO11m 960 FP16 with previous clean refiner; not approved for robot control"
        ),
        overall_90_percent_goal_achieved=False,
        deployed_to_robot=False,
        limitations=[
            "all groups analyzed after fixed predictions; no longer untouched",
            "external per-image pretraining exposure unknown",
            "latency excludes loading, disk, digest, network, robot; no stable-FPS claim",
            "highest-confidence query permits any same-class instance; no language identity check",
        ],
    )
    path = ROOT / "runs/A_parent_candidates_20261209_v1/comparison.json"
    path.write_text(json.dumps(output, indent=2), encoding="utf-8")
    (train / "test_v5_new/point_score.json").write_text(
        json.dumps(reports[1]["point"], indent=2), encoding="utf-8"
    )
    verification = dict(
        groups_scored=len(results),
        exact_pixel_overlap_across_all_prior_and_five_test_groups=0,
        all_score_fields_and_source_sha_equal=True,
        final_training_epochs=20,
        new_weight_sha256=sha(train / "best.pt"),
        comparison_sha256=sha(path),
    )
    (train / "verification.json").write_text(json.dumps(verification, indent=2), encoding="utf-8")
    report_path = ROOT / "docs/research/A/local_rua/parent-detector-optimization-20261209.zh-CN.md"
    links = re.findall(r"\]\(([^)]+)\)", report_path.read_text(encoding="utf-8"))
    for link in links:
        assert (report_path.parent / link).exists(), link
    print(json.dumps(dict(verification=verification, pairs=paired)))


if __name__ == "__main__":
    main()
