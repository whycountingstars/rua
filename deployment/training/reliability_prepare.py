import argparse
import hashlib
import json
import re
import tarfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np


def scene_signature(content):
    content = re.sub(r"\(:language[^\n]*", "", content)
    content = re.sub(r"\(:obj_of_interest.*?\)", "", content, flags=re.S)
    goal = content.find("(:goal")
    content = content[:goal] if goal >= 0 else content
    return hashlib.sha256(" ".join(content.split()).encode()).hexdigest()


def repair_plan(source, dest):
    plan = json.loads(source.read_text(encoding="utf-8"))
    root = Path(__file__).absolute().parents[2]
    families = defaultdict(list)
    for task in plan["tasks"]:
        bddl = (
            root
            / "external/LIBERO-PRO/liberopro/liberopro/bddl_files"
            / task["suite"]
            / task["bddl"]
        )
        task["scene_signature"] = scene_signature(bddl.read_text(encoding="utf-8"))
        families[task["scene_signature"]].append(task)
    rejected = []
    for tasks in families.values():
        splits = {r["split"] for r in tasks}
        if "train" in splits and len(splits) > 1:
            rejected.extend(r for r in tasks if r["split"] == "train")
    plan["tasks"] = [r for r in plan["tasks"] if r not in rejected]
    plan["schema"] = "rua.reliability.plan.v2"
    plan["parent_plan_sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
    plan["rejected_scene_overlap_train_tasks"] = rejected
    plan["counts"] = dict(Counter(r["split"] for r in plan["tasks"]))
    with dest.open("x", encoding="utf-8") as handle:
        json.dump(plan, handle, ensure_ascii=False, indent=2)
    print(json.dumps(dict(plan=str(dest), counts=plan["counts"], rejected=len(rejected))))


def prepare(plan_path, data, out):
    plan = json.loads(plan_path.read_text())
    allowed = {(r["suite"], r["task"]): r for r in plan["tasks"]}
    rows, excluded = [], []
    groups, scenes, hashes = {}, {}, {}
    coverage = {split: Counter() for split in ["train", "validation", "test"]}
    for path in sorted((data / "truth").glob("*.json")):
        row = json.loads(path.read_text())
        task = allowed.get((row["suite"], row["task"]))
        if task is None:
            excluded.append(row["frame_id"])
            continue
        row["scene_signature"] = task["scene_signature"]
        for index, key in [
            (groups, row["split_group"]),
            (scenes, row["scene_signature"]),
            (hashes, row["source_pixel_sha256"]),
            (hashes, row["pixel_sha256"]),
        ]:
            if index.setdefault(key, row["split"]) != row["split"]:
                raise ValueError("Scene/pixel leakage across splits")
        if hashlib.sha256((data / row["image"]).read_bytes()).hexdigest() != row["image_sha256"]:
            raise ValueError("RGB file changed")
        truth = np.load(data / row["mask"], allow_pickle=False)["instance_map"]
        for item in row["instances"]:
            mask = truth == item["mask_id"]
            if int(mask.sum()) != item["visible_pixels"]:
                raise ValueError("Mask pixel mismatch")
            if mask.any():
                x, y = item["anchor_xy"]
                if not mask[y, x]:
                    raise ValueError("Oracle audit anchor outside target")
                coverage[row["split"]][item["category"]] += 1
        rows.append(row)
    expected = len(plan["tasks"]) * len(plan["seeds"]) * 8
    if len(rows) != expected:
        raise ValueError(f"Incomplete collection {len(rows)}/{expected}")
    for split in ["validation", "test"]:
        missing = set(coverage[split]) - set(coverage["train"])
        if missing:
            raise ValueError("Evaluation categories lack visible train positives: " + str(missing))
    out.mkdir(parents=True, exist_ok=True)
    (out / "manifest.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (out / "plan.json").write_bytes(plan_path.read_bytes())
    report = dict(
        status="passed",
        frames=len(rows),
        expected_frames=expected,
        splits=dict(Counter(r["split"] for r in rows)),
        positive_queries=coverage,
        excluded_scene_overlap_frames=excluded,
        unique_source_images=len({r["source_pixel_sha256"] for r in rows}),
        unique_scene_signatures=len(scenes),
        plan_sha256=hashlib.sha256(plan_path.read_bytes()).hexdigest(),
        model_input_fields=(
            "RGB only; target class/rank applied after detector; no masks/IDs/positions to model"
        ),
    )
    (out / "audit.json").write_text(json.dumps(report, indent=2))
    files = {
        "plan.json": out / "plan.json",
        "manifest.jsonl": out / "manifest.jsonl",
        "audit.json": out / "audit.json",
    }
    for row in rows:
        files[row["image"]] = data / row["image"]
        files[row["mask"]] = data / row["mask"]
        label = row["image"].replace("images/", "labels/").replace(".jpg", ".txt")
        files[label] = data / label
    chunks = []
    current, size = [], 0
    for name, path in sorted(files.items()):
        if current and size + path.stat().st_size > 1_500_000:
            chunks.append(current)
            current, size = [], 0
        current.append((name, path))
        size += path.stat().st_size
    if current:
        chunks.append(current)
    manifest = []
    for i, members in enumerate(chunks):
        target = out / f"part_{i:03}.tar.gz"
        with tarfile.open(target, "w:gz") as archive:
            for name, path in members:
                archive.add(path, arcname=name)
        manifest.append(
            dict(
                name=target.name,
                size=target.stat().st_size,
                sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
            )
        )
    (out / "parts.json").write_text(json.dumps(manifest, indent=2))
    print(
        json.dumps(
            dict(
                frames=len(rows),
                splits=report["splits"],
                parts=len(manifest),
                bytes=sum(p["size"] for p in manifest),
            )
        )
    )


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    repair = sub.add_parser("repair")
    repair.add_argument("--source", type=Path, required=True)
    repair.add_argument("--dest", type=Path, required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("--plan", type=Path, required=True)
    prep.add_argument("--data", type=Path, required=True)
    prep.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "repair":
        repair_plan(args.source, args.dest)
    else:
        prepare(args.plan, args.data, args.out)


if __name__ == "__main__":
    main()
