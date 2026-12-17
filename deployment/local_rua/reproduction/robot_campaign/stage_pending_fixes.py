import base64
import hashlib
import json
from pathlib import Path

from remote_access import REMOTE_CODE, node_connection, run


def main():
    source = Path(__file__).resolve().parent
    project = source.parents[3]
    out = project / "runs/A_robot_campaign_20261212_v1"
    probe = (out / "probe_fast_original_sim_v2.sh").read_text("utf-8")
    probe = probe.replace("fast_original_sim_probe_v2", "fast_original_sim_probe_v3")
    probe = probe.replace("fast_sim_overlay_v1", "fast_sim_overlay_v2")
    probe = probe.replace("fast_sim_overlay_build_v1", "fast_sim_overlay_build_v2")
    (out / "probe_fast_original_sim_v3.sh").write_text(probe, encoding="utf-8", newline="\n")
    files = {
        "retry_logiv_v2.py": (source / "retry_logiv_v2.py").read_bytes(),
        "probe_fast_original_sim_v3.sh": probe.encode(),
    }
    encoded = {name: base64.b64encode(data).decode() for name, data in files.items()}
    script = f"""import base64,json,pathlib,subprocess
root=pathlib.Path({REMOTE_CODE!r})
out=root/'overnight_20261212'
for name,data in json.loads({json.dumps(encoded)!r}).items():
 p=out/name
 decoded=base64.b64decode(data)
 if p.exists() and p.read_bytes()!=decoded:raise ValueError('existing_different_source')
 p.write_bytes(decoded)
logiv='''set -uo pipefail
RC_CODE={REMOTE_CODE}
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
RC_OUT="$RC_CODE/overnight_20261212"
while [ ! -f "$RC_OUT/projection_v1.exit" ]; do sleep 10; done
export CUDA_HOME="$RC_ENV/cuda128" PATH="$RC_ENV/cuda128/bin:$PATH"
export LD_LIBRARY_PATH="$RC_ENV/cuda128/lib:${{LD_LIBRARY_PATH:-}}"
export CUDA_VISIBLE_DEVICES=GPU-4adf067f-bd30-4574-7589-70f416641e1c
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONUNBUFFERED=1
"$RC_ENV/env/bin/python" "$RC_OUT/retry_logiv_v2.py" > "$RC_OUT/logiv_retry_v2.log" 2>&1
printf '%s\\n' "$?" > "$RC_OUT/logiv_retry_v2.exit"
'''
(out/'run_logiv_retry_v2.sh').write_text(logiv)
subprocess.run(['tmux','new-session','-d','-s','rua-logiv-retry-20261212',
 'bash '+str(out/'run_logiv_retry_v2.sh')],check=True)
subprocess.run(['tmux','new-session','-d','-s','rua-fast-sim-probe-v3-20261212',
 'bash '+str(out/'probe_fast_original_sim_v3.sh')+' > '+
 str(out/'fast_original_sim_probe_v3.log')+' 2>&1'],check=True)
print(json.dumps({{'queued_LOGIV_retry_v2':True,'queued_original_Fast_sim_v3':True}}))
"""
    with node_connection("207") as client:
        receipt = run(client, "python3 -", script)
    receipt["files"] = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    (out / "pending_fixes_stage_receipt_v1.json").write_text(
        json.dumps(receipt, indent=2), encoding="utf-8"
    )
    print(json.dumps(receipt))
    if receipt["returncode"]:
        raise SystemExit(receipt["returncode"])


if __name__ == "__main__":
    main()
