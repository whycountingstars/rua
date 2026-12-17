set -u
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
date --iso-8601=seconds
for name in offline_install_v2 supplements runtime207 build_runtime_v2; do
  printf '%s\n' "$name"
  if [ -f "$RC_CODE/$name.exit" ]; then cat "$RC_CODE/$name.exit"; fi
  if [ -f "$RC_CODE/logs/$name.log" ]; then tail -n 10 "$RC_CODE/logs/$name.log"; fi
done
ps -u "$(id -un)" -o pid,ppid,etime,pcpu,stat,args | rg 'install_offline_v2.py|build_runtime.py|pip install|pip wheel|install_supplement.py' || true
python3 - <<'PY'
import pathlib,json
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211')
if (r/'runtime_wheels').exists():
 print(json.dumps({'runtime_bytes':sum(p.stat().st_size for p in (r/'runtime_wheels').glob('*.whl')),'runtime_verified':len(list((r/'runtime_wheels').glob('*.verified.json')))}))
for name in ['offline_install_wheels_v2.json','build_toppra.json','offline_install_report.json']:
 if (r/'logs'/name).is_file(): print(name,(r/'logs'/name).read_text()[-1500:])
PY
