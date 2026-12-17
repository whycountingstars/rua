import importlib
import os
import runpy
import shutil
import site
import sys
import types
import zipfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).absolute().parents[2]
LOCAL = ROOT / "runs/A_official_parts_20261209_v1/local"
site.addsitedir(str(LOCAL / "deps"))
PACO = LOCAL / "paco"
if not PACO.exists():
    PACO.mkdir()
    with zipfile.ZipFile(ROOT / "runs/A_official_parts_20261209_v1/paco_zip.zip") as archive:
        archive.extractall(PACO)
detection_root = next((LOCAL / "detectron").iterdir())
zoo_configs = detection_root / "detectron2/model_zoo/configs"
if not zoo_configs.exists():
    shutil.copytree(detection_root / "configs", zoo_configs)
sys.path[:0] = [
    str(LOCAL / "deps"),
    str(next((LOCAL / "detectron").iterdir())),
    str(next(PACO.iterdir())),
]
uncompiled = types.ModuleType("detectron2._C")
sys.modules["detectron2._C"] = uncompiled
if not hasattr(Image, "LINEAR"):
    Image.LINEAR = Image.Resampling.BILINEAR
if "--import-only" in sys.argv:
    for package in ("detectron2.data", "detectron2.modeling", "paco.models.roi_heads"):
        importlib.import_module(package)

    print("LOCAL_PACO_IMPORTS_PASSED", flush=True)
    raise SystemExit(0)
os.environ["CUDA_VISIBLE_DEVICES"] = "0"
os.environ["TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD"] = "1"
parent_crops = "--parent-crops" in sys.argv
sys.argv = [
    str(ROOT / "deployment/training/official_part_infer.py"),
    "--code",
    str(next(PACO.iterdir())),
    "--weights",
    str(LOCAL / "paco_r50.pth"),
    "--data",
    str(LOCAL / "png_inputs"),
    "--inputs",
    str(LOCAL / "png_inputs/inputs.jsonl"),
    "--out",
    str(LOCAL / os.environ.get("RUA_LOCAL_RUN", "paco_local83_v1")),
]
if parent_crops:
    sys.argv.append("--parent-crops")
runpy.run_path(sys.argv[0], run_name="__main__")
