import argparse
import json
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "deployment/training"))
from reliability_remote import BASE, PYTHON, execute, node_connection  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--node", default="204")
    args = parser.parse_args()
    out = ROOT / "runs/A_hybrid_20261204_onnx"
    out.mkdir(exist_ok=True)
    export_root = BASE + "/hybrid7_export"
    with node_connection(args.node) as node:
        command = (
            f"mkdir -p {export_root}/deps; {PYTHON} -m pip install --no-deps "
            f"--target {export_root}/deps onnx==1.17.0"
        )
        result = execute(node, "timeout 180 bash -c " + shlex.quote(command), seconds=190)
        (out / "install.json").write_text(json.dumps(result, indent=2))
        if result["exit_code"]:
            raise RuntimeError("ONNX isolated dependency install failed")
        code = f"""
import os,pathlib,shutil,hashlib,json,torch
os.environ['YOLO_AUTOINSTALL']='false';torch.set_num_threads(4)
from ultralytics import YOLO
root=pathlib.Path({export_root!r});source=pathlib.Path({BASE!r})/'A_reliability_20261203_r2/inference.pt'
expected='4615791bb0f968069855bc951c1951c2fe805e3fbb3f47fa969c35cf8913ff13'
assert hashlib.sha256(source.read_bytes()).hexdigest()==expected
destination=root/'locator.pt'
shutil.copyfile(source,destination)
model=YOLO(str(destination))
path=model.export(format='onnx',imgsz=640,dynamic=False,simplify=False,opset=17,device='cpu')
p=pathlib.Path(path)
report=dict(path=str(p),bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
 source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),classes=model.names)
(root/'manifest.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report),flush=True)
"""
        result = execute(
            node,
            f"env PYTHONPATH={export_root}/deps:{BASE}/deps "
            f"YOLO_CONFIG_DIR={BASE}/settings OMP_NUM_THREADS=4 timeout 180 {PYTHON} -u -",
            code,
            seconds=190,
        )
        (out / "export.json").write_text(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
