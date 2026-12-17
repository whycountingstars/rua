import hashlib
import json
import shlex
from datetime import datetime, timedelta, timezone
from pathlib import Path

from remote_access import REMOTE_CODE, node_connection, run


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    source = Path(__file__).parent
    project = source.parents[3]
    base = project / "runs/A_robot_campaign_20261212_v1"
    out = base / "fast_recovery_delivery_v1"
    out.mkdir(exist_ok=False)
    original_delivery = base / "fast_original_policy_delivery_v2"
    service = (source / "fast4b_service.py").read_bytes()
    text = service.decode().replace("\r\n", "\n")
    before = "        loading_info=loading,"
    after = "        loading_info={key: sorted(value) if isinstance(value, set) else value for key, value in loading.items()},"
    if text.count(before) != 1:
        raise ValueError("service_serialization_transform_mismatch")
    (out / "fast4b_service_v5.py").write_text(
        text.replace(before, after), encoding="utf-8", newline="\n"
    )
    original = (original_delivery / "fast_original_policy_v2.py").read_bytes()
    text = original.decode().replace("fast_original_policy_v2", "fast_original_policy_v3")
    text = text.replace("fast_original_policy_plan_v2.json", "fast_original_policy_plan_v3.json")
    text = text.replace("fast_service_failed.json", "fast_service_failed_v2.json")
    launcher = out / "fast_original_policy_v3.py"
    launcher.write_text(text, encoding="utf-8", newline="\n")
    plan = json.loads((original_delivery / "fast_original_policy_plan_v2.json").read_bytes())
    plan["implementation_sha256"] = {
        launcher.name: sha(launcher.read_bytes()),
        "fast_libero_python.sh": plan["implementation_sha256"]["fast_libero_python.sh"],
    }
    plan["recovery_parent_launcher_sha256"] = sha(original)
    plan["recovery_reason"] = "service_identity_JSON_serialization_error_before_any_policy_attempt"
    plan_path = out / "fast_original_policy_plan_v3.json"
    plan_path.write_text(json.dumps(plan, indent=2), encoding="utf-8")
    shared = (source / "fast_shared_experiment.py").read_bytes()
    (out / "fast_shared_experiment_v3.py").write_text(
        shared.decode().replace("fast_service_failed.json", "fast_service_failed_v2.json"),
        encoding="utf-8",
        newline="\n",
    )
    shell = out / "run_fast_recovery_v1.sh"
    shell.write_text(
        f"""set -uo pipefail
RC_CODE={shlex.quote(REMOTE_CODE)}
RC_OUT="$RC_CODE/overnight_20261212"
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
export CUDA_HOME="$RC_ENV/cuda128" PATH="$RC_ENV/cuda128/bin:$PATH"
export LD_LIBRARY_PATH="$RC_ENV/cuda128/lib:${{LD_LIBRARY_PATH:-}}"
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONUNBUFFERED=1
if [ "$1" = model ]; then
 /mnt/conda/wangxiaoyu/rua/coder-env/bin/python "$RC_CODE/fast_recovery_delivery_v1/fast4b_service_v5.py" --checkpoint "$RC_OUT/Fast-RUA-4B-SFT" --device-uuid GPU-7bb12e58-504b-5087-3b96-36f762ff70a3 --out "$RC_OUT/fast_service_v2" --port 19321 --max-requests 512 --max-input-tokens 24000
 status=$?
 printf '%s\\n' "$status" > "$RC_OUT/fast_service_v2.exit"
 printf '{{"returncode":%s,"error":"service_exited"}}\\n' "$status" > "$RC_OUT/fast_service_failed_v2.json"
 exit "$status"
fi
if [ "$1" = original ]; then
 /mnt/conda/wangxiaoyu/rua/coder-env/bin/python "$RC_CODE/fast_original_policy_v3.py"
 status=$?
 printf '%s\\n' "$status" > "$RC_OUT/fast_original_queue_v3.exit"
 exit "$status"
fi
waited=0
while [ ! -f "$RC_OUT/fast_original_policy_v3/finished.json" ]; do
 if [ -f "$RC_OUT/fast_original_queue_v3.exit" ] || [ -f "$RC_OUT/fast_service_failed_v2.json" ]; then exit 1; fi
 if [ "$waited" -ge 18000 ]; then exit 124; fi
 sleep 10
 waited=$((waited+10))
done
"$RC_ENV/env/bin/python" "$RC_CODE/fast_recovery_delivery_v1/fast_shared_experiment_v3.py" --root "$RC_CODE" --out "$RC_OUT/fast_shared_v3" --uuid GPU-4adf067f-bd30-4574-7589-70f416641e1c
status=$?
printf '%s\\n' "$status" > "$RC_OUT/fast_shared_queue_v3.exit"
exit "$status"
""",
        encoding="utf-8",
        newline="\n",
    )
    manifest = dict(
        frozen_at_shanghai=datetime.now(timezone(timedelta(hours=8))).isoformat(),
        parent_service_sha256=sha(service),
        parent_original_launcher_sha256=sha(original),
        parent_shared_launcher_sha256=sha(shared),
        only_model_service_change="serialize_loading_info_sets_as_sorted_lists",
        no_policy_attempts_retried=True,
        original_harness_then_shared_executor=True,
        model_and_episode_settings_unchanged=True,
        files_sha256={p.name: sha(p.read_bytes()) for p in out.iterdir()},
    )
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    payload = f"""import hashlib,json,pathlib,subprocess
r=pathlib.Path({REMOTE_CODE!r});o=r/'overnight_20261212';d=r/'fast_recovery_delivery_v1'
for name,expected in {manifest["files_sha256"]!r}.items():
 if hashlib.sha256((d/name).read_bytes()).hexdigest()!=expected:raise ValueError('recovery_upload_changed:'+name)
if hashlib.sha256((r/'fast4b_service.py').read_bytes()).hexdigest()!={sha(service)!r}:raise ValueError('parent_service_changed')
if list((o/'fast_service_v1').glob('request_*')):raise ValueError('refuse_recovery_after_model_requests')
for name in ['fast_original_policy_v2','fast_shared_v2']:
 if list((o/name).rglob('episodes.jsonl')) or (o/name/'commands.json').exists():raise ValueError('refuse_recovery_after_policy_attempt')
if (o/'fast_service_v2').exists() or (o/'fast_original_policy_v3').exists() or (o/'fast_shared_v3').exists():raise ValueError('recovery_already_started')
uuid='GPU-7bb12e58-504b-5087-3b96-36f762ff70a3'
memory=subprocess.check_output(['nvidia-smi','-i',uuid,'--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True)
processes=subprocess.check_output(['nvidia-smi','--query-compute-apps=gpu_uuid,pid','--format=csv,noheader'],text=True)
if int(memory.strip())>256 or any(x.startswith(uuid) for x in processes.splitlines()):raise ValueError('model_device_not_free')
retired=[]
for session in ['rua-fast-shared-v2-20261212','rua-fast-original-v2-20261212']:
 if subprocess.run(['tmux','has-session','-t',session],capture_output=True).returncode==0:
  subprocess.run(['tmux','kill-session','-t',session],check=True);retired.append(session)
for name in ['fast_original_policy_v3.py','fast_original_policy_plan_v3.json']:
 target=r/name
 if target.exists():raise ValueError('target_exists:'+name)
 target.write_bytes((d/name).read_bytes())
for role in ['model','original','shared']:
 command='bash '+str(d/'run_fast_recovery_v1.sh')+' '+role+' > '+str(o/('fast_'+role+'_queue_v3.log'))+' 2>&1'
 subprocess.run(['tmux','new-session','-d','-s','rua-fast-'+role+'-v3-20261212',command],check=True)
receipt={{'retired_waiting_sessions':retired,'policy_attempts_before_recovery':0,'previous_error_preserved':True,'manifest_sha256':hashlib.sha256((d/'manifest.json').read_bytes()).hexdigest()}}
(o/'fast_recovery_stage_v1.json').write_text(json.dumps(receipt,indent=2))
print(json.dumps(receipt))
"""
    with node_connection("207") as client:
        result = run(
            client, "mkdir -p -- " + shlex.quote(REMOTE_CODE + "/fast_recovery_delivery_v1")
        )
        if result["returncode"]:
            raise RuntimeError(result)
        with client.open_sftp() as sftp:
            for path in out.iterdir():
                sftp.put(str(path), REMOTE_CODE + "/fast_recovery_delivery_v1/" + path.name)
        receipt = run(client, "python3 -", payload)
    (out / "stage_receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps(receipt))
    if receipt["returncode"]:
        raise RuntimeError("fast_recovery_stage_failed")


if __name__ == "__main__":
    main()
