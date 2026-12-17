import hashlib
import json
import shlex
from datetime import datetime, timedelta, timezone
from pathlib import Path

from remote_access import REMOTE_CODE, node_connection, run


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    source = Path(__file__).parent
    project = source.parents[3]
    base = project / 'runs/A_robot_campaign_20261212_v1'
    parent = base / 'fast_recovery_delivery_v1'
    out = base / 'fast_recovery_delivery_v2'
    out.mkdir(exist_ok=True)
    service = (parent / 'fast4b_service_v5.py').read_text(encoding='utf-8')
    needle = '                messages = copy.deepcopy(request["messages"])\n'
    replacement = needle + '                for message in messages:\n                    if isinstance(message.get("content"), str):\n                        message["content"] = [{"type": "text", "text": message["content"]}]\n'
    if service.count(needle) != 1:
        raise ValueError('message_normalization_transform_mismatch')
    service_path = out / 'fast4b_service_v6.py'
    service_path.write_text(service.replace(needle, replacement), encoding='utf-8', newline='\n')
    parent_launcher = (parent / 'fast_original_policy_v3.py').read_text(encoding='utf-8')
    launcher = out / 'fast_original_policy_v4.py'
    launcher.write_text(parent_launcher.replace('fast_original_policy_v3', 'fast_original_policy_v4'), encoding='utf-8', newline='\n')
    plan = json.loads((parent / 'fast_original_policy_plan_v3.json').read_bytes())
    plan['implementation_sha256'] = {
        launcher.name: sha(launcher),
        'fast_libero_python.sh': plan['implementation_sha256']['fast_libero_python.sh'],
    }
    plan['recovery_parent_launcher_sha256'] = sha(parent / 'fast_original_policy_v3.py')
    plan['recovery_parent_service_sha256'] = sha(parent / 'fast4b_service_v5.py')
    plan['recovery_reason'] = 'normalize_string_message_content_to_text_blocks_after_real_template_failure'
    plan_path = out / 'fast_original_policy_plan_v4.json'
    plan_path.write_text(json.dumps(plan, indent=2), encoding='utf-8')
    shared = (parent / 'fast_shared_experiment_v3.py').read_text(encoding='utf-8')
    (out / 'fast_shared_experiment_v4.py').write_text(shared.replace('fast_service_failed_v2.json', 'fast_service_failed_v3.json'), encoding='utf-8', newline='\n')
    shell = out / 'run_fast_recovery_v2.sh'
    shell.write_text(f'''set -uo pipefail
RC_CODE={shlex.quote(REMOTE_CODE)}
RC_OUT="$RC_CODE/overnight_20261212"
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
export CUDA_HOME="$RC_ENV/cuda128" PATH="$RC_ENV/cuda128/bin:$PATH"
export LD_LIBRARY_PATH="$RC_ENV/cuda128/lib:${{LD_LIBRARY_PATH:-}}"
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONUNBUFFERED=1
if [ "$1" = model ]; then
 /mnt/conda/wangxiaoyu/rua/coder-env/bin/python "$RC_CODE/fast_recovery_delivery_v2/fast4b_service_v6.py" --checkpoint "$RC_OUT/Fast-RUA-4B-SFT" --device-uuid GPU-7bb12e58-504b-5087-3b96-36f762ff70a3 --out "$RC_OUT/fast_service_v3" --port 19321 --max-requests 512 --max-input-tokens 24000
 status=$?; printf '%s\\n' "$status" > "$RC_OUT/fast_service_v3.exit"; printf '{{"returncode":%s,"error":"service_exited"}}\\n' "$status" > "$RC_OUT/fast_service_failed_v3.json"; exit "$status"
fi
if [ "$1" = original ]; then
 /mnt/conda/wangxiaoyu/rua/coder-env/bin/python "$RC_CODE/fast_original_policy_v4.py"; status=$?; printf '%s\\n' "$status" > "$RC_OUT/fast_original_queue_v4.exit"; exit "$status"
fi
waited=0
while [ ! -f "$RC_OUT/fast_original_policy_v4/finished.json" ]; do
 if [ -f "$RC_OUT/fast_original_queue_v4.exit" ] || [ -f "$RC_OUT/fast_service_failed_v3.json" ]; then exit 1; fi
 if [ "$waited" -ge 18000 ]; then exit 124; fi
 sleep 10; waited=$((waited+10))
done
"$RC_ENV/env/bin/python" "$RC_CODE/fast_recovery_delivery_v2/fast_shared_experiment_v4.py" --root "$RC_CODE" --out "$RC_OUT/fast_shared_v4" --uuid GPU-4adf067f-bd30-4574-7589-70f416641e1c
status=$?; printf '%s\\n' "$status" > "$RC_OUT/fast_shared_queue_v4.exit"; exit "$status"
''', encoding='utf-8', newline='\n')
    manifest = dict(
        frozen_at_shanghai=datetime.now(timezone(timedelta(hours=8))).isoformat(),
        parent_manifest_sha256=sha(parent / 'manifest.json'),
        parent_service_sha256=sha(parent / 'fast4b_service_v5.py'),
        parent_launcher_sha256=sha(parent / 'fast_original_policy_v3.py'),
        only_new_change='normalize string message content to text blocks',
        no_model_or_episode_setting_change=True,
        no_retries_of_prior_policy_attempts=True,
        files_sha256={p.name: sha(p) for p in out.iterdir() if p.name != 'manifest.json'},
    )
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    payload = f'''import hashlib,json,pathlib,subprocess
r=pathlib.Path({REMOTE_CODE!r});o=r/'overnight_20261212';d=r/'fast_recovery_delivery_v2'
for name,expected in {manifest['files_sha256']!r}.items():
 if hashlib.sha256((d/name).read_bytes()).hexdigest()!=expected:raise ValueError('upload_changed:'+name)
uuid='GPU-7bb12e58-504b-5087-3b96-36f762ff70a3'
memory=subprocess.check_output(['nvidia-smi','-i',uuid,'--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True)
processes=subprocess.check_output(['nvidia-smi','--query-compute-apps=gpu_uuid,pid','--format=csv,noheader'],text=True)
if int(memory.strip())>256 or any(x.startswith(uuid) for x in processes.splitlines()):raise ValueError('model_device_not_free')
for old in ['fast_service_v3','fast_original_policy_v4','fast_shared_v4']:
 if (o/old).exists(): raise ValueError('new_target_exists:'+old)
for role in ['model','original','shared']:
 command='bash '+str(d/'run_fast_recovery_v2.sh')+' '+role+' > '+str(o/('fast_'+role+'_queue_v4.log'))+' 2>&1'
 subprocess.run(['tmux','new-session','-d','-s','rua-fast-'+role+'-v4-20261212',command],check=True)
receipt={{'previous_attempts_preserved':True,'new_service_change_only':True,'manifest_sha256':hashlib.sha256((d/'manifest.json').read_bytes()).hexdigest()}}
(o/'fast_recovery_stage_v2.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt))
'''
    with node_connection('207') as client:
        result = run(client, 'mkdir -p -- ' + shlex.quote(REMOTE_CODE + '/fast_recovery_delivery_v2'))
        if result['returncode']:
            raise RuntimeError(result)
        with client.open_sftp() as sftp:
            for path in out.iterdir():
                sftp.put(str(path), REMOTE_CODE + '/fast_recovery_delivery_v2/' + path.name)
        receipt = run(client, 'python3 -', payload)
    (out / 'stage_receipt.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
    print(json.dumps(receipt))


if __name__ == '__main__':
    main()
