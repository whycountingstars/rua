set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
tmux new-session -d -s rua-fast4b-download-20261212 "python3 -u '$RC_CODE/download_fast4b.py' > '$RC_CODE/overnight_20261212/fast4b_download.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/overnight_20261212/fast4b_download.exit'"
tmux list-sessions
python3 - <<'PY'
import pathlib
for folder in ['/home/wangxiaoyu/rua/checkpoints','/mnt/conda/wangxiaoyu/rua']:
 r=pathlib.Path(folder)
 print('checkpoint_candidates',[str(p) for p in r.glob('**/*sam3*')][:20])
for p in [pathlib.Path('/mnt/conda/wangxiaoyu/rua/coder-env/bin/python'),pathlib.Path('/mnt/conda/wangxiaoyu/rua/env/bin/python')]:
 print('existing_interpreter',str(p),p.exists())
PY
