python3 - <<'PY'
import json,pathlib
p=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211/overnight_20261212/fast_shared_v11/commands.json')
for x in json.loads(p.read_bytes()): print(x['label'],x['returncode'],x['seconds'])
PY
