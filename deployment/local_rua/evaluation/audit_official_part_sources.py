import argparse
import ast
import hashlib
import json
import tarfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath

import requests
import yaml


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def fetch_source(item, out):
    name, url = item
    try:
        response = requests.get(url, timeout=(10, 30))
        response.raise_for_status()
        raw = response.content
        with (out / name).open("xb") as handle:
            handle.write(raw)
        return {"url": url, "file": name, "status": response.status_code, "sha256": digest(raw)}
    except requests.RequestException as exc:
        return {"url": url, "file": name, "error_type": type(exc).__name__, "error": str(exc)}


def label_path(image):
    marker = "/images/"
    return "/labels/".join(image.rsplit(marker, 1)).rsplit(".", 1)[0] + ".txt"


def audit_training(base, labels, manifest_path):
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    by_image = {row["image_id"]: row for row in manifest["images"]}
    members = {}
    with tarfile.open(labels / "labels.tar.gz") as archive:
        for member in archive.getmembers():
            assert member.isfile()
            members[member.name] = archive.extractfile(member).read()
    package = json.loads((labels / "package.json").read_text(encoding="utf-8"))
    assert digest((labels / "labels.tar.gz").read_bytes()) == package["sha256"]
    reports = {}
    for model in ("bbox", "seg"):
        run = base / "final_received" / (model + "40_r2")
        config = yaml.safe_load((run / "dataset.yaml").read_text(encoding="utf-8"))
        args = yaml.safe_load((run / "training/args.yaml").read_text(encoding="utf-8"))
        expected_dataset = "data_seg" if model == "seg" else "data_bbox"
        assert config["path"].endswith("/" + expected_dataset)
        counts = []
        for filename, split in (("train.txt", "train"), ("calibration.txt", "val")):
            images = (run / filename).read_text(encoding="utf-8").splitlines()
            for image in images:
                image_path = PurePosixPath(image)
                image_id = int(image_path.stem)
                record = by_image[image_id]
                assert record["split"] == split
                assert image.startswith(config["path"] + "/images/" + split + "/")
                derived = label_path(image)
                relative = str(PurePosixPath(derived).relative_to(config["path"]))
                if model == "seg":
                    raw = members[relative]
                    assert raw == (labels / relative).read_bytes()
                    rows = [line.split() for line in raw.decode().splitlines() if line]
                    assert len(rows) == len(record["parts"])
                    assert all(len(row) >= 7 and (len(row) - 1) % 2 == 0 for row in rows)
                    counts.extend(len(row) for row in rows)
        log = (base / "final_received" / (model + "40_r2.log")).read_text(encoding="utf-8")
        reports[model] = {
            "task": args["task"],
            "dataset_path": config["path"],
            "training_list_images": len((run / "train.txt").read_text().splitlines()),
            "calibration_list_images": len((run / "calibration.txt").read_text().splitlines()),
            "segment_label_rows_checked": len(counts),
            "segment_label_token_counts": sorted(set(counts)),
            "runtime_version_log": log.splitlines()[:3],
            "remote_label_bytes_or_cache_not_available": True,
        }
    return {
        "models": reports,
        "segment_archive_sha256": package["sha256"],
        "archive_labels": len(members),
        "claim_scope": "Archived paths/local polygons checked; remote consumed bytes unverified",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    sources = [
        (
            "ultralytics_8.3.221_utils.py",
            "https://raw.githubusercontent.com/ultralytics/ultralytics/v8.3.221/ultralytics/data/utils.py",
        ),
        (
            "ultralytics_8.3.221_base.py",
            "https://raw.githubusercontent.com/ultralytics/ultralytics/v8.3.221/ultralytics/data/base.py",
        ),
    ]
    with ThreadPoolExecutor(max_workers=2) as pool:
        fetched = list(pool.map(lambda item: fetch_source(item, args.out), sources))
    upstream_check = {"sources": fetched, "img2label_paths_executed": False}
    utility = args.out / sources[0][0]
    if utility.is_file():
        tree = ast.parse(utility.read_text(encoding="utf-8"))
        function = next(
            node
            for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "img2label_paths"
        )
        code = ast.Module(body=[function], type_ignores=[])
        namespace = {"os": __import__("os")}
        exec(compile(code, str(utility), "exec"), namespace)
        sample = "/cached/data_seg/images/train/000000001526.jpg"
        expected = "/cached/data_seg/labels/train/000000001526.txt"
        import os

        native_sample, native_expected = sample.replace("/", os.sep), expected.replace("/", os.sep)
        assert namespace["img2label_paths"]([native_sample]) == [native_expected]
        upstream_check["img2label_paths_executed"] = True
    training = audit_training(
        Path("runs/A_part_training_20261209_v1"),
        Path("runs/A_part_segmentation_labels_20261209_v2"),
        Path("runs/B_paco_parts_20261209_v2/manifest.json"),
    )
    archive = Path("runs/A_official_parts_20261209_v1/partglee_code.zip")
    with zipfile.ZipFile(archive) as handle:
        prefix = handle.namelist()[0].split("/")[0] + "/"
        config_name = "projects/PartGLEE/configs/Training/Joint-Training-RN50.yaml"
        raw = handle.read(prefix + config_name)
        with (args.out / "partglee_training_RN50.yaml").open("xb") as target:
            target.write(raw)
        training_source = {"member": prefix + config_name, "sha256": digest(raw)}
    result = {
        "archived_training_path_audit": training,
        "upstream_label_path_check": upstream_check,
        "official_training_config": training_source,
        "source_sha256": digest(Path(__file__).read_bytes()),
        "new_model_or_simulation_calls": 0,
    }
    with (args.out / "training_path_review.json").open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
