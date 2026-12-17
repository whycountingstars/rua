import argparse
import hashlib
import json
import math
from pathlib import Path


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def inspect(run, config_path):
    done, manifest, loaded = [
        read(run / name) for name in ["complete.json", "merge_manifest.json", "load.json"]
    ]
    config = read(config_path)
    if done["status"] != "complete" or done["model_requests"] != 64:
        raise ValueError("Incomplete fixed32 merge comparison")
    if not done.get("original_memory_restored"):
        raise ValueError("Original in-memory weights not verified restored")
    modules = manifest["modules"]
    if set(modules) != set(config["targets"]):
        raise ValueError("Merged module set differs from fixed adapter architecture")
    identity = hashlib.sha256(
        json.dumps(
            {name: metadata["merged_sha256"] for name, metadata in modules.items()}, sort_keys=True
        ).encode()
    ).hexdigest()
    if identity != manifest["merged_tensor_identity_sha256"]:
        raise ValueError("Merged tensor aggregate identity differs")
    if manifest["original_weight_files_modified"] is not False:
        raise ValueError("Original weight file mutation reported")
    prior = "e3519804c60bea3b784651b66a1c73111686cd37a9d9b9462a524c5fdfb1bfc5"
    if manifest["original_adapter_sha256"] != prior or loaded["adapter_sha256"] != prior:
        raise ValueError("Merge source differs from frozen B10 candidate")
    for metadata in modules.values():
        for field in ["delta_abs_max", "rounding_abs_max"]:
            if not math.isfinite(metadata[field]) or metadata[field] < 0:
                raise ValueError("Invalid merge diagnostic")
        if metadata["dtype"] != "torch.bfloat16" or not metadata["shape"]:
            raise ValueError("Unexpected merged dtype or shape")
        if not 0 <= metadata["changed_elements"] <= math.prod(metadata["shape"]):
            raise ValueError("Invalid changed element count")
    rows = [json.loads(line) for line in (run / "predictions.jsonl").read_text().splitlines()]
    if any(row["merged_tensor_identity_sha256"] != identity for row in rows):
        raise ValueError("Prediction merged tensor identity differs")
    return dict(
        modules=len(modules),
        source_adapter_sha256=prior,
        merged_tensor_identity_sha256=identity,
        elements=sum(math.prod(m["shape"]) for m in modules.values()),
        changed_elements=sum(m["changed_elements"] for m in modules.values()),
        max_delta=max(m["delta_abs_max"] for m in modules.values()),
        max_rounding=max(m["rounding_abs_max"] for m in modules.values()),
        cpu_merge_s=manifest["cpu_merge_s"],
        load_s=loaded["load_s"],
        original_memory_restored=True,
        original_weight_files_modified=False,
        full_merged_model_exported=False,
        scope="Manifest/source/response identity audit; per-tensor hashes produced remotely, "
        "not recomputed from local full base weights",
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--adapter-config", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = inspect(args.run, args.adapter_config)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
