import argparse
import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

os.environ["CUDA_VISIBLE_DEVICES"] = "0"
ROOT = Path(__file__).absolute().parents[2]
DEPS = ROOT / "runs/A_official_parts_20261209_v1/local"
sys.path[:0] = [str(DEPS / "deps312"), str(DEPS / "deps"), str(ROOT)]


def load_refiner():
    source = ROOT / "deployment/training/part_crop_refiner.py"
    spec = importlib.util.spec_from_file_location("frozen_crop_refiner", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.SIZE = 256
    return module


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--epochs", type=int, default=40)
    args = parser.parse_args()
    out = ROOT / "runs/A_part_crop_highres_20261209_v1"
    out.mkdir(exist_ok=False)
    source = ROOT / "deployment/training/part_crop_refiner.py"
    code = source.read_bytes()
    (out / "base_source.py").write_bytes(code)
    manifest = ROOT / "runs/B_part_expanded_20261209_v1/manifest.json"
    plan = {
        "crop_size": 256,
        "epochs": args.epochs,
        "batch": 32,
        "checkpoint_selection": (
            "original fixed internal selection; macro point hit minus 0.15 negative alarm rate"
        ),
        "benchmark_used_for_selection": False,
        "base_source_sha256": hashlib.sha256(code).hexdigest(),
        "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
        "change_from_B_v1": "112 to 256 pixel crop; 16 to 40 epochs; batch 64 to 32",
    }
    (out / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    module = load_refiner()
    module.train(
        SimpleNamespace(
            manifest=manifest,
            backbone=ROOT / "runs/B_part_crop_refiner_20261209_v1/resnet18-f37072fd.pth",
            out=out,
            device="cuda:0",
            epochs=args.epochs,
            batch=32,
        )
    )
