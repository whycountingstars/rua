set -u
python3 - <<'PY'
import pathlib,json
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211')
d=r/'assets/embodiments/aloha-agilex'
print(json.dumps({'robot_files':[str(p.relative_to(d)) for p in d.rglob('*') if p.is_file()]}))
o=r/'F_pilot/campaign/official'
for p in o.rglob('*.py'):
 t=p.read_text(errors='replace')
 if 'curobo_left' in t or ('curobo' in t and ('yaml.dump' in t or 'safe_dump' in t)):
  print(str(p),t[:18000])
for p in (r/'F_pilot/campaign/logs').glob('materialize*'):
 print(p.name,p.read_text()[-8000:])
PY
