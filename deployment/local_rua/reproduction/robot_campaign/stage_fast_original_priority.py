import hashlib
import json
import shlex
from datetime import datetime, timedelta, timezone
from pathlib import Path

from remote_access import REMOTE_CODE, node_connection, run


def main():
    source = Path(__file__).parent
    project = source.parents[3]
    old = project / "runs/A_robot_campaign_20261212_v1/fast_original_policy_delivery_v1"
    out = project / "runs/A_robot_campaign_20261212_v1/fast_original_policy_delivery_v2"
    out.mkdir(exist_ok=False)
    plan = json.loads((old / "fast_original_policy_plan.json").read_bytes())
    original = (old / "fast_original_policy.py").read_bytes()
    if (
        hashlib.sha256(original).hexdigest()
        != plan["implementation_sha256"]["fast_original_policy.py"]
    ):
        raise ValueError("old_original_launcher_changed")
    text = original.decode("utf-8").replace("\r\n", "\n")
    changes = {
        '"fast_original_policy_v1"': '"fast_original_policy_v2"',
        '"fast_original_policy_plan.json"': '"fast_original_policy_plan_v2.json"',
        '        shared = run / "fast_shared_v1/finished.json"\n': "",
        "if probe.is_file() and shared.is_file():": "if probe.is_file():",
    }
    for before, after in changes.items():
        if text.count(before) != 1:
            raise ValueError("priority_transform_mismatch:" + before)
        text = text.replace(before, after)
    launcher = out / "fast_original_policy_v2.py"
    launcher.write_text(text, encoding="utf-8", newline="\n")
    wrapper = out / "fast_libero_python.sh"
    wrapper.write_bytes((old / wrapper.name).read_bytes())
    plan.update(
        frozen_at_shanghai=datetime.now(timezone(timedelta(hours=8))).isoformat(),
        shared_executor_finished_before_using_same_model=False,
        original_harness_finished_before_shared_executor=True,
        original_v1_prepared_wait_only_retained=True,
        priority_change_before_any_model_or_policy_outcome=True,
        launcher_parent_sha256=hashlib.sha256(original).hexdigest(),
        generated_launcher_newlines="LF",
        launcher_transforms=changes,
        implementation_sha256={
            p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in [launcher, wrapper]
        },
    )
    plan_path = out / "fast_original_policy_plan_v2.json"
    plan_path.write_text(json.dumps(plan, indent=2), encoding="utf-8")
    shell = out / "run_fast_priority_v2.sh"
    shell.write_text(
        f"""set -euo pipefail
RC_CODE={shlex.quote(REMOTE_CODE)}
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
export CUDA_HOME="$RC_ENV/cuda128" PATH="$RC_ENV/cuda128/bin:$PATH"
export LD_LIBRARY_PATH="$RC_ENV/cuda128/lib:${{LD_LIBRARY_PATH:-}}"
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONUNBUFFERED=1
if [ "$1" = original ]; then
 exec /mnt/conda/wangxiaoyu/rua/coder-env/bin/python "$RC_CODE/fast_original_policy_v2.py"
fi
while [ ! -f "$RC_CODE/overnight_20261212/fast_original_policy_v2/finished.json" ]; do
 sleep 10
done
exec "$RC_ENV/env/bin/python" "$RC_CODE/fast_shared_experiment.py" \\
 --root "$RC_CODE" --out "$RC_CODE/overnight_20261212/fast_shared_v2" \\
 --uuid GPU-4adf067f-bd30-4574-7589-70f416641e1c
""",
        encoding="utf-8",
        newline="\n",
    )
    with node_connection("207") as client:
        with client.open_sftp() as sftp:
            for path in [launcher, plan_path, shell]:
                sftp.put(str(path), REMOTE_CODE + "/" + path.name)
        payload = f"""import hashlib,json,os,pathlib,signal,subprocess,time
r=pathlib.Path({REMOTE_CODE!r});o=r/'overnight_20261212'
if (o/'fast_service_v1').exists() or (o/'fast4b_uploaded_verified.json').exists():
 raise ValueError('refuse_priority_change_after_model_started')
for name in ['fast_original_policy_v1','fast_shared_v1']:
 attempted=bool(list((o/name).rglob('episodes.jsonl')))
 attempted=attempted or ((o/name/'commands.json').exists() and name.startswith('fast_original'))
 if attempted:
  raise ValueError('refuse_priority_change_after_policy_attempt')
expected={plan["implementation_sha256"]!r}
for name,sha in expected.items():
 if hashlib.sha256((r/name).read_bytes()).hexdigest()!=sha:
  raise ValueError('priority_upload_mismatch:'+name)
retired=[]
for session in ['rua-fast-original-20261212','rua-fast-shared-20261212']:
 subprocess.run(['tmux','kill-session','-t',session],check=True)
 retired.append(session)
for p in pathlib.Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:args=(p/'cmdline').read_bytes().split(b'\\0')
 except (OSError,PermissionError):continue
 target=[str(r/'fast_original_policy.py').encode(),str(r/'fast_shared_experiment.py').encode()]
 if len(args)>1 and args[1] in target:
  os.kill(int(p.name),signal.SIGTERM)
  retired.append(int(p.name))
sessions=[('original','rua-fast-original-v2-20261212'),('shared','rua-fast-shared-v2-20261212')]
for role,session in sessions:
 command='bash '+str(r/{shell.name!r})+' '+role+' > '+str(o/('fast_'+role+'_queue_v2.log'))+' 2>&1'
 subprocess.run(['tmux','new-session','-d','-s',session,command],check=True)
receipt={{'retired_waiting_sessions_and_children':retired,'original_first':True,
 'old_directories_retained':True,'no_policy_attempt_before_switch':True,
 'model_or_single_episode_settings_changed':False}}
(o/'fast_priority_v2.json').write_text(json.dumps(receipt,indent=2))
print(json.dumps(receipt))
"""
        receipt = run(client, "python3 -", payload)
    (out / "stage_receipt.json").write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt))
    if receipt["returncode"]:
        raise RuntimeError("fast_priority_stage_failed")


if __name__ == "__main__":
    main()
