import json
import shlex
import sys
from pathlib import Path

from reliability_remote import BASE, PYTHON, execute
from reliability_stage import keepalive

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection  # noqa: E402


def main():
    local = ROOT / "runs/A_reliability_20261203_postchecks"
    local.mkdir(exist_ok=True)
    with node_connection("207") as node:
        keepalive(node)
        with node.open_sftp() as sftp:
            for name in [
                "reliability_adapter_check.py",
                "reliability_dynamic_run.py",
                "reliability_run.py",
                "reliability_score.py",
                "reliability_export_inference.py",
            ]:
                sftp.put(str(ROOT / "deployment/training" / name), BASE + "/" + name)
            sftp.put(
                str(ROOT / "deployment/perception/segmentation_locator.py"),
                BASE + "/segmentation_locator.py",
            )
        script = f"""
set -eu
test -f {BASE}/A_reliability_20261203_r2/result.json
A_RELIABILITY_GPU=$(python3 - <<'PY'
import pathlib,subprocess
root=pathlib.Path({BASE!r});gpu=(root/'A_reliability_20261203_r2/gpu_uuid.txt').read_text()
rows=subprocess.check_output(['nvidia-smi','--query-gpu=uuid,memory.used','--format=csv,noheader,nounits'],text=True,timeout=12)
used={{r.split(',')[0].strip():int(r.split(',')[1]) for r in rows.splitlines()}}
choices=[key for key,value in used.items() if value<128
 and key!='GPU-00000000-0000-0000-0000-000000000000']
if used.get(gpu,999999)>=128:gpu=choices[0] if choices else ''
assert gpu and used.get(gpu,999999)<128,'No verified idle GPU available'
print(gpu)
PY
)
export CUDA_VISIBLE_DEVICES=$A_RELIABILITY_GPU
printf '%s' "$A_RELIABILITY_GPU" > {BASE}/postchecks_gpu_uuid.txt
export PYTHONPATH={BASE}/deps
export YOLO_CONFIG_DIR={BASE}/settings
export OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4
test -f {BASE}/A_reliability_20261203_r2/inference_manifest.json || \\
 timeout 120 {PYTHON} -u {BASE}/reliability_export_inference.py \\
 --result {BASE}/A_reliability_20261203_r2
test -f {BASE}/A_reliability_20261203_r2/adapter_check.json || \\
 timeout --kill-after=20 180 {PYTHON} -u {BASE}/reliability_adapter_check.py \\
 --result {BASE}/A_reliability_20261203_r2 --data {BASE}/data_r2 \\
 --adapter-dir {BASE} --out {BASE}/A_reliability_20261203_r2/adapter_check.json
timeout --kill-after=20 300 {PYTHON} -u {BASE}/reliability_dynamic_run.py \\
 --model-result {BASE}/A_reliability_20261203_terminal --data {BASE}/data_r2 \\
 --out {BASE}/A_reliability_20261203_r1_matched
timeout --kill-after=20 300 {PYTHON} -u {BASE}/reliability_dynamic_run.py \\
 --model-result {BASE}/A_reliability_20261203_r2 --data {BASE}/dynamic_data \\
 --out {BASE}/A_reliability_20261203_r2_old_dynamic
"""
        remote_script = BASE + "/postchecks.sh"
        with node.open_sftp() as sftp:
            with sftp.open(remote_script, "w") as handle:
                handle.write(script)
        result = execute(
            node,
            "tmux new-session -d -s rua-A_reliability_postchecks "
            + shlex.quote(
                "timeout --kill-after=20 900 bash "
                + remote_script
                + " > "
                + BASE
                + "/postchecks.log 2>&1"
            ),
            seconds=30,
        )
        (local / "launch.json").write_text(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
