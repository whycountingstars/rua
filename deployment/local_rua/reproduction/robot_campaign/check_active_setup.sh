set -u
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
date --iso-8601=seconds
for name in objects207 toolkit_local offline_install; do
  printf '%s\n' "$name"
  if [ -f "$RC_CODE/$name.exit" ]; then cat "$RC_CODE/$name.exit"; fi
  if [ -f "$RC_CODE/logs/$name.log" ]; then tail -n 8 "$RC_CODE/logs/$name.log"; fi
done
ls -lh "$RC_CODE/downloads/objects.zip"
python3 - <<'PY'
import json,pathlib
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211/uploads')
print(json.dumps({p.name:sum(q.stat().st_size for q in p.glob('*.part')) for p in r.iterdir() if p.is_dir()}))
PY
