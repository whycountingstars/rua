import json
from pathlib import Path

from remote_access import REMOTE_CODE, node_connection, run


def main():
    script = f"""import hashlib,json,pathlib,subprocess
r=pathlib.Path({REMOTE_CODE!r});out=r/'overnight_20261212'
if (out/'fast_service_v1').exists() or (out/'fast4b_uploaded_verified.json').exists():
 raise ValueError('refuse_queue_change_after_model_ready')
old=out/'run_fast_model_v1.sh'
data=old.read_bytes()
needle=b' --out "$RC_OUT/fast_service_v1" --port 19321'
if data.count(needle)!=1:raise ValueError('unexpected_existing_model_queue')
new=data.replace(needle,needle+b' --max-requests 512')
target=out/'run_fast_model_v2.sh'
if target.exists():raise ValueError('refuse_existing_queue_v2')
panes=subprocess.check_output(['tmux','list-panes','-t','rua-fast-model-20261212','-F','#{{pane_current_command}}'],text=True)
if panes.strip() not in {{'bash','sleep'}}:raise ValueError('unexpected_active_model_session')
target.write_bytes(new)
subprocess.run(['tmux','kill-session','-t','rua-fast-model-20261212'],check=True)
command='bash '+str(target)+' > '+str(out/'fast_model_queue_v2.log')+' 2>&1'
subprocess.run(['tmux','new-session','-d','-s','rua-fast-model-v2-20261212',command],check=True)
receipt={{'previous_queue_sha256':hashlib.sha256(data).hexdigest(),
 'new_queue_sha256':hashlib.sha256(new).hexdigest(),
 'service_source_sha256':hashlib.sha256((r/'fast4b_service.py').read_bytes()).hexdigest(),
 'previous_global_requests':160,'global_requests':512,
 'episode_limits_unchanged':True,'model_not_started':True,
 'reason':('11 shared cases up to 12 decisions plus '
 '2 original cases up to 40 replies exceeds global 160')}}
(out/'fast_service_budget_v2.json').write_text(json.dumps(receipt,indent=2))
print(json.dumps(receipt))
"""
    with node_connection("207") as client:
        receipt = run(client, "python3 -", script)
    out = Path(__file__).resolve().parents[4] / "runs/A_robot_campaign_20261212_v1"
    (out / "fast_service_budget_v2.receipt.json").write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt))
    if receipt["returncode"]:
        raise RuntimeError("budget_queue_stage_failed")


if __name__ == "__main__":
    main()
