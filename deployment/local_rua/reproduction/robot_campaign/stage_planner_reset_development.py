import base64
import hashlib
import json
from pathlib import Path

from remote_access import REMOTE_CODE, node_connection, run


def main():
    project = Path(__file__).resolve().parents[4]
    delivery = project / "runs/A_robot_campaign_20261212_v1/planner_reset_delivery_v1"
    files = {
        path.name: dict(
            data=base64.b64encode(path.read_bytes()).decode(),
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        )
        for path in delivery.glob("*.py")
    }
    script = f"""import base64,hashlib,json,pathlib,subprocess
root=pathlib.Path({REMOTE_CODE!r})
files=json.loads({json.dumps(files)!r})
for name,item in files.items():
 data=base64.b64decode(item['data'])
 if hashlib.sha256(data).hexdigest()!=item['sha256']:raise ValueError('delivery_integrity')
 p=root/name
 if p.exists() and p.read_bytes()!=data:raise ValueError('refuse_different_existing_source')
 p.write_bytes(data)
layouts=root/'overnight_20261212/planner_reset_layouts_v1'
layouts.mkdir(exist_ok=False)
plan={{'tasks':['stack_bowls_two_79dfa1'],'seeds':[110001,110002,110003],'scope':'development_only'}}
(layouts/'plan.json').write_text(json.dumps(plan,indent=2))
(layouts/'stack_bowls_two_79dfa1').symlink_to(root/'overnight_20261212/baseline_v1/stack_bowls_two_79dfa1',target_is_directory=True)
command='''set -uo pipefail
RC_CODE={REMOTE_CODE}
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
export CUDA_HOME="$RC_ENV/cuda128" PATH="$RC_ENV/cuda128/bin:$PATH"
export LD_LIBRARY_PATH="$RC_ENV/cuda128/lib:${{LD_LIBRARY_PATH:-}}"
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONUNBUFFERED=1
cd "$RC_CODE"
"$RC_ENV/env/bin/python" "$RC_CODE/resident_reset_experiment.py" \\
 --root "$RC_CODE" --baseline "$RC_CODE/overnight_20261212/planner_reset_layouts_v1" \\
 --out "$RC_CODE/overnight_20261212/planner_reset_v1" \\
 --uuid GPU-f500bc79-b91d-2603-82e4-6ff7068fa9cf \\
 > "$RC_CODE/overnight_20261212/planner_reset_v1.log" 2>&1
printf '%s\\n' "$?" > "$RC_CODE/overnight_20261212/planner_reset_v1.exit"
'''
launcher=root/'overnight_20261212/run_planner_reset_v1.sh'
launcher.write_text(command)
subprocess.run(['tmux','new-session','-d','-s','rua-planner-reset-20261212',
 'bash '+str(launcher)],check=True)
print(json.dumps({{'queued':True,
 'files':{{name:item['sha256'] for name,item in files.items()}},'new_layouts':False}}))
"""
    with node_connection("207") as client:
        result = run(client, "python3 -", script)
    (delivery / "remote_stage_receipt.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    print(json.dumps(result))
    if result["returncode"]:
        raise SystemExit(result["returncode"])


if __name__ == "__main__":
    main()
