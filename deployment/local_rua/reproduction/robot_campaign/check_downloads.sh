set -u
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
date --iso-8601=seconds
tail -n 20 "$RC_CODE/logs/bootstrap200.log"
if [ -f "$RC_CODE/bootstrap200.exit" ]; then cat "$RC_CODE/bootstrap200.exit"; fi
. /usr/local/bin/SCI_NET use us2 >/dev/null
python3 - <<'PY'
import concurrent.futures, json, urllib.request, time
urls=['https://huggingface.co/api/datasets/TianxingChen/RoboTwin2.0/tree/main','https://hf-mirror.com/api/datasets/TianxingChen/RoboTwin2.0/tree/main','https://pypi.org/simple/uv/','https://github.com/astral-sh/python-build-standalone/releases/latest']
def check(url):
    t=time.monotonic()
    try:
        with urllib.request.urlopen(url, timeout=25) as r:
            return dict(url=url,status=r.status,seconds=time.monotonic()-t,sample=r.read(100).decode(errors='replace'))
    except Exception as e:
        return dict(url=url,error=type(e).__name__+':'+str(e),seconds=time.monotonic()-t)
with concurrent.futures.ThreadPoolExecutor(4) as pool:
    print(json.dumps(list(pool.map(check,urls)),indent=2))
PY
