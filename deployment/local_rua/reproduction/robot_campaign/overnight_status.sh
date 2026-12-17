set -u
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
date --iso-8601=seconds
nvidia-smi --query-gpu=uuid,memory.used,utilization.gpu --format=csv,noheader
tmux list-sessions 2>/dev/null || true
tail -n 8 "$RC_CODE/overnight_20261212/baseline_v1.log"
for rc_log in "$RC_CODE"/overnight_20261212/baseline_v1/*_episode.log; do
  [ -f "$rc_log" ] || continue
  echo "$rc_log"
  tail -n 3 "$rc_log"
done
python3 - <<'PY'
import hashlib,json,pathlib,tarfile
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211')
paths=[]
for branch in ['F_pilot','R_pilot']:
 paths.extend(p for p in (r/branch/'runtime').rglob('*') if p.is_file() and '__pycache__' not in str(p))
 paths.extend(p for p in (r/branch/'campaign/candidates').rglob('*') if p.is_file() and '__pycache__' not in str(p))
for name in ['compile_once_entry.py','matched_entry.py','retry_matched.py']:
 paths.append(r/name)
out=r/'overnight_20261212'
manifest=[{'path':str(p.relative_to(r)),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(paths)]
(out/'previous_pilot_source_manifest.json').write_text(json.dumps(manifest,indent=2))
with tarfile.open(out/'previous_pilot_sources.tar.gz','w:gz') as tar:
 for p in paths:tar.add(p,arcname=p.relative_to(r))
 tar.add(out/'previous_pilot_source_manifest.json',arcname='manifest.json')
print('source_bundle_files',len(paths))
PY
