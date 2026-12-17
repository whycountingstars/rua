set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
python3 - <<'PY'
import hashlib,json,pathlib,tarfile
r=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211/overnight_20261212')
p=r/'B_fast_execution.tar.gz'
if hashlib.sha256(p.read_bytes()).hexdigest()!='e4d5af22dd57a453dff3abe326d7d504350074b46dfbdd17cb468430d08945b4':raise ValueError('fast_delivery_hash_mismatch')
out=r/'fast_delivery'
out.mkdir(exist_ok=False)
with tarfile.open(p) as a:a.extractall(out,filter='data')
print('FAST_DELIVERY_STAGED',len(list(out.rglob('*'))))
for p in sorted((r/'baseline_v1').glob('place_phone*log')):
 print(p.name,'\n'.join(p.read_text(errors='replace').splitlines()[-5:]))
print('FAST_DOWNLOAD_TAIL','\n'.join((r/'fast4b_download_v2.log').read_text(errors='replace').splitlines()[-6:]))
PY
