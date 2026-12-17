set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
export CUDA_VISIBLE_DEVICES=''
cd "$RC_CODE"
"$RC_ENV/env/bin/python" "$RC_CODE/F_pilot/campaign/official/scripts/update_embodiment_config_path.py" > "$RC_CODE/logs/official_robot_config_generation.log" 2>&1
"$RC_ENV/env/bin/python" - <<'PY'
import hashlib,json,pathlib,yaml
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211')
rows=[]
for p in sorted((r/'assets/embodiments').rglob('*_tmp.yml')):
 q=p.with_name(p.name.replace('_tmp.yml','.yml'))
 if not q.is_file(): raise RuntimeError('missing_generated_robot_config:'+str(q))
 expected=p.read_text().replace('${ASSETS_PATH}',str(r)).replace('$ASSETS_PATH',str(r))
 if q.read_text()!=expected: raise RuntimeError('official_config_generation_mismatch')
 yaml.safe_load(q.read_text())
 rows.append(dict(template=str(p),generated=str(q),sha256=hashlib.sha256(q.read_bytes()).hexdigest()))
(r/'robot_configs_generated.json').write_text(json.dumps(rows,indent=2))
print(json.dumps(dict(configs_verified=len(rows))))
PY
tmux new-session -d -s rua-rc-f-actual-v2 "bash '$RC_CODE/run_f_pilot.sh' GPU-4adf067f-bd30-4574-7589-70f416641e1c > '$RC_CODE/logs/f_actual_v2.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/f_actual_v2.exit'"
