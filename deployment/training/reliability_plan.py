import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).absolute().parents[2]
sys.path[:0] = [str(ROOT / "deployment"), str(ROOT / "deployment/perception")]
from catalog_coverage import parse_objects  # noqa: E402
from dataset import split_for  # noqa: E402
from local_env import configure  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    configure()
    from liberopro.liberopro import benchmark

    previous = set()
    for name in [
        "perception_snapshots_20261203_v3",
        "A_fresh_test_20261203_r2_highres",
        "A_fresh_validation_20261203_r2_highres",
    ]:
        for line in (ROOT / "runs" / name / "episodes.jsonl").read_text().splitlines():
            row = json.loads(line)
            if row["split"] != "train":
                previous.add(row["bddl_sha256"])
    catalog = []
    for name in [
        "libero_object_swap",
        "libero_goal_swap",
        "libero_spatial_swap",
        "libero_10_swap",
        "libero_goal_task",
        "libero_spatial_task",
    ]:
        suite = benchmark.get_benchmark(name)()
        for task in range(suite.get_num_tasks()):
            path = Path(suite.get_task_bddl_file_path(task))
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            group = name + "/bddl:" + digest
            catalog.append(
                dict(
                    suite=name,
                    task=task,
                    bddl=path.name,
                    bddl_sha256=digest,
                    split_group=group,
                    split=split_for(group),
                    objects=parse_objects(path.read_text(encoding="utf-8")),
                )
            )
    chosen = [r for r in catalog if r["split"] == "train" and r["bddl_sha256"] not in previous]
    covered = set(c for r in chosen for c in r["objects"].values())
    fresh = [
        r
        for r in catalog
        if r["split"] != "train"
        and r["bddl_sha256"] not in previous
        and set(r["objects"].values()) <= covered
    ]
    for split in ["validation", "test"]:
        options = [r for r in fresh if r["split"] == split]
        chosen.extend(options)
        if not options:
            raise ValueError("No fresh covered evaluation families for " + split)
    plan = dict(
        schema="rua.reliability.plan.v1",
        goal_visible_hit_rate_gt=0.90,
        scope=(
            "Closed-set LIBERO-PRO simulation, unseen BDDL families; not real-world or task success"
        ),
        model="YOLO11s-seg full fine-tune, pretrained COCO, all layers trainable",
        model_repo="Ultralytics/YOLO11",
        model_revision="8b8ac7d1fae7468f85dbf89670dd66f41f485aab",
        seeds=[0, 13, 29],
        size=640,
        views_per_seed=4,
        collection=(
            "Two actual cameras, 4 preplanned arm poses, native simulation masks; "
            "no model-driven sample selection"
        ),
        epochs=100,
        imgsz=640,
        batch=16,
        optimizer="AdamW",
        lr0=0.001,
        selection="Best validation checkpoint; confidence chosen from fixed validation grid only",
        confidence_grid=[0.05, 0.1, 0.2, 0.35, 0.5],
        test_policy=(
            "One terminal test after validation selection; "
            "failed tests remain diagnostics for later rounds"
        ),
        strict_scoring=(
            "Point must lie in correct visible instance mask; refusals and missing "
            "outputs count as misses; no tiny-object exclusions"
        ),
        duplicate_queries="Visible left/right ordering in image, never hidden instance suffix",
        action_control_enabled=False,
        previous_evaluation_bddl_hashes=sorted(previous),
        classes=sorted(covered),
        tasks=chosen,
        catalog=catalog,
        counts=dict(Counter(r["split"] for r in chosen)),
    )
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / "plan.json"
    with target.open("x", encoding="utf-8") as handle:
        json.dump(plan, handle, ensure_ascii=False, indent=2)
    (args.out / "plan.sha256").write_text(hashlib.sha256(target.read_bytes()).hexdigest())
    print(json.dumps({k: plan[k] for k in ["counts", "classes", "tasks"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
