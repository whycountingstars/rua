set -euo pipefail
RC_OUT=/home/wangxiaoyu/rua/robot_campaign_20261211/overnight_20261212
export PYTHONPATH="$RC_OUT/fast_official_source/harness/src"
/mnt/conda/wangxiaoyu/rua/coder-env/bin/python - <<'PY'
import dataclasses,importlib,json,pathlib,traceback
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211')
out=r/'overnight_20261212/fast_original_caller_preflight_v1.json'
report={'status':'started','imports':{}}
for name in ['rua_harness.runtime.episode','rua_harness.benches.libero.session','httpx','yaml','cv2','scipy','PIL']:
 try:
  module=importlib.import_module(name)
  report['imports'][name]={'ok':True,'file':getattr(module,'__file__',None)}
 except Exception as error:
  report['imports'][name]={'ok':False,'error_type':type(error).__name__,'error':str(error)}
try:
 from rua_harness.benches.run import settings_for
 plan=json.loads((r/'fast_original_policy_plan.json').read_bytes())
 report['actual_settings']={}
 for case in plan['cases']:
  settings=settings_for('libero',case['task'],str(r/'overnight_20261212/fast_official_source/harness/config/benches.yml'),[f'{k}={v}' for k,v in plan['settings'].items()])
  if settings.script or settings.api_proxy or settings.api_base!='http://127.0.0.1:19321/v1':
   raise ValueError('unexpected_script_proxy_or_route_override')
  report['actual_settings'][case['task']]=dataclasses.asdict(settings)
 report['status']='passed' if all(x['ok'] for x in report['imports'].values()) else 'failed'
except Exception as error:
 report.update(status='failed',error_type=type(error).__name__,error=str(error),traceback=traceback.format_exc())
out.write_text(json.dumps(report,indent=2))
print(json.dumps(report))
PY
