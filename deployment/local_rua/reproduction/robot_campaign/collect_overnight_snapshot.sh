set -euo pipefail
python3 - <<'PY'
import hashlib,io,json,os,pathlib,tarfile,time
root=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211')
r=root/'overnight_20261212'
metadata_only=os.environ.get('RUA_SNAPSHOT_METADATA_ONLY')=='1'
visuals_only=os.environ.get('RUA_SNAPSHOT_VISUALS_ONLY')=='1'
stamp=time.strftime('%Y%m%dT%H%M%S')+('_visuals' if visuals_only else '_metadata' if metadata_only else '')
out=r/('snapshot_'+stamp+'.tar.gz')
files=[]
excluded={'official','scratch','__pycache__','slots','FastDownward','VAL','VAL_build','Fast-RUA-4B-SFT','checkpoint_config'}
for branch in ['baseline_v1','resident_v1','projection_v1','logiv_v1','planner_reset_v1','fast_shared_v1',
               'fast_service_v1','fast_original_sim_probe_v1','fast_original_sim_probe_v2',
               'fast_original_sim_probe_v3','fast_original_sim_probe_v4','logiv_retry_v2','replay_v1',
               'selective_confirmation_v1','fast_original_policy_v1','fast_original_policy_v2','fast_shared_v2',
               'can_projection_confirmation_v1','observe_profile_v1','observe_profile_v2',
               'logiv_evidence_v1','evidence_gate_delivery','capture_reuse_development_v1',
               'can_projection_replication_v2','anchor_sensor_probe_v1','anchor_confirmation_v1',
               'head_capture_development_v1','fresh_control_v1','fresh_resume_v1','anchor_replay_v1','anchor_replay_v2',
               'fast_service_v2','fast_original_policy_v3','fast_shared_v3']:
 for p in (r/branch).rglob('*'):
  if p.is_file() and not excluded.intersection(p.relative_to(r).parts):files.append(p)
for p in r.iterdir():
 if p.is_file() and p.suffix in {'.json','.log','.exit'} and not p.name.startswith(('snapshot_','latest_snapshot')):files.append(p)
for name in ['overnight_baseline.py','resident_experiment.py','measured_entry.py','compile_once_entry.py','projection_entry.py','projection_contracts.json','projection_experiment.py','run_logiv_prepared.py',
             'capture_reuse_entry.py','capture_reuse_experiment.py','capture_development_tasks.json',
             'can_projection_replication_plan_v2.json','fast4b_service.py',
             'fast_original_policy_v2.py','fast_original_policy_plan_v2.json',
             'fast_original_policy_v3.py','fast_original_policy_plan_v3.json']:
 p=root/name
 if p.is_file():files.append(p)
for branch in ['anchor_sensor_delivery_v1','anchor_confirmation_delivery_v1','fresh_control_delivery_v1','fresh_resume_delivery_v1','anchor_replay_delivery_v1','anchor_replay_delivery_v2','fast_recovery_delivery_v1']:
 for p in (root/branch).glob('*'):
  if p.is_file():files.append(p)
for name in ['head_capture_entry.py','head_capture_experiment.py','head_capture_tasks.json']:
 p=root/name
 if p.is_file():files.append(p)
for name in ['logiv_tools_v1/entrypoints.json','logiv_tools_v1/smoke_plan.json','gpt4o_probe.receipt.json']:
 p=r/name
 if p.is_file():files.append(p)
files=sorted(set(files))
if visuals_only:
 files=[p for p in files if (any(x in p.parts for x in ['replay_v1','anchor_replay_v1','anchor_replay_v2']) and p.name in {'initial.png','final.png','replay.mp4','replay.json'})
        or (any(x.startswith('fast_original_sim_probe_v') for x in p.parts)
            and p.name in {'agentview_rgb.png','wrist_rgb.png','review.json'})
        or ('capture_reuse_development_v1' in p.parts and p.parent.name=='observation_00'
            and p.name in {'rgb.png','depth_mm.npy','calibration.json'})
        or ('anchor_sensor_probe_v1' in p.parts and p.parent.name.startswith('observation_')
            and p.name in {'rgb.png','depth_mm.npy','calibration.json'})
        or ('head_capture_development_v1' in p.parts and p.parent.name=='observation_00'
            and p.name in {'rgb.png','depth_mm.npy','calibration.json'})]
if metadata_only:
 files=[p for p in files if p.suffix not in {'.png','.jpg','.gif','.jpeg','.npz','.npy','.mp4','.pkl'}
        and 'official_source_assets_scripts' not in p.parts]
manifest=[]
with tarfile.open(out,'w:gz',compresslevel=3) as a:
 for p in files:
  data=p.read_bytes()
  name=str(p.relative_to(root))
  info=tarfile.TarInfo(name);info.size=len(data)
  a.addfile(info,io.BytesIO(data))
  manifest.append({'path':name,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()})
 data=json.dumps({'files':manifest,'active_snapshot_not_claimed_final':True},indent=2).encode()
 info=tarfile.TarInfo('manifest.json');info.size=len(data)
 a.addfile(info,io.BytesIO(data))
mp=r/('snapshot_'+stamp+'.manifest.json')
mp.write_bytes(data)
receipt={'archive':str(out),'manifest':str(mp),'files':len(files),'bytes':out.stat().st_size,'sha256':hashlib.sha256(out.read_bytes()).hexdigest()}
(r/'latest_snapshot.json').write_text(json.dumps(receipt,indent=2))
print(json.dumps(receipt))
PY
