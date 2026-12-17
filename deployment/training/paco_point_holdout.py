import os
import runpy
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).absolute().parents[2]
test = ROOT / "runs/A_part_official_test_20261209_v1/inputs"
out = ROOT / "runs/A_part_point_refiner_20261209_v1/test_official_paco"
os.environ["TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD"] = "1"
original = runpy.run_path


def configured_run(path, *args, **kwargs):
    argv = sys.argv
    argv[argv.index("--data") + 1] = str(test)
    argv[argv.index("--inputs") + 1] = str(test / "inputs.jsonl")
    argv[argv.index("--out") + 1] = str(out)
    return original(path, *args, **kwargs)


with patch.object(runpy, "run_path", configured_run):
    original(str(ROOT / "deployment/training/official_part_local.py"), run_name="__main__")
