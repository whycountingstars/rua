set -euo pipefail
python3 - <<'PY'
import hashlib,json,os,pathlib,signal,subprocess,time
root=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211')
parts=list((root/'downloads/object_parts').glob('*.part'))
stopped=[]
if len(parts) <= 15:
    expected=str(root/'parallel_asset.py')
    for proc in pathlib.Path('/proc').iterdir():
        if not proc.name.isdigit():
            continue
        try:
            argv=(proc/'cmdline').read_bytes().split(b'\0')
            if expected.encode() in argv and proc.stat().st_uid == os.getuid():
                os.kill(int(proc.name),signal.SIGTERM)
                stopped.append(dict(pid=int(proc.name),script=expected,reason='no_new_chunk_after_repeated_network_failures'))
        except (OSError,ProcessLookupError):
            pass
assets=[]
for path in sorted((root/'downloads').glob('*.verified.json')):
    assets.append(json.loads(path.read_bytes()))
prepared={}
for arm in ('F','R'):
    campaign=root/(arm+'_pilot')/'campaign'
    config=json.loads((campaign/'campaign.json').read_bytes())
    prepared[arm]=dict(scope=config['reproduction_scope'],seeds=json.loads((campaign.parent/'execution_plan.json').read_bytes())['seeds'],
        episode_rows=len((campaign/'results/episodes.jsonl').read_text().splitlines()) if (campaign/'results/episodes.jsonl').exists() else 0)
logs={name:(root/'logs'/name).read_text(errors='replace')[-1800:] for name in ['assets_parallel.log','packages_http.log','toolkit.log']}
gpu=subprocess.run(['nvidia-smi','--query-gpu=index,uuid,memory.used,utilization.gpu','--format=csv,noheader'],capture_output=True,text=True,timeout=20).stdout
report=dict(unix_time=time.time(),prepared=prepared,verified_assets=assets,
    object_chunk_count=len(parts),object_chunk_bytes=sum(p.stat().st_size for p in parts),
    stopped_failed_downloads=stopped,logs=logs,gpu=gpu,robot_episodes_completed=0,
    blocker='Torch unavailable; full objects archive and CUDA toolkit unverified; simulator never initialized')
(root/'checkpoint_20261211.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
PY
