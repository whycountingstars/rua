set -u
. /usr/local/bin/SCI_NET use us2 >/dev/null
python3 - <<'PY'
import concurrent.futures, json, time, urllib.request
urls=['https://mirrors.aliyun.com/pypi/simple/torch/','https://pypi.tuna.tsinghua.edu.cn/simple/torch/','https://pypi.org/simple/torch/','https://download.pytorch.org/whl/cu128/torch/']
def check(url):
    t=time.monotonic()
    try:
        with urllib.request.urlopen(url,timeout=15) as r:
            return dict(url=url,status=r.status,seconds=time.monotonic()-t)
    except Exception as e:
        return dict(url=url,error=type(e).__name__,seconds=time.monotonic()-t)
with concurrent.futures.ThreadPoolExecutor(4) as pool:
    print(json.dumps(list(pool.map(check,urls)),indent=2))
PY
tail -n 8 /home/wangxiaoyu/rua/robot_campaign_20261211/logs/bootstrap200.log
tail -n 8 /home/wangxiaoyu/rua/robot_campaign_20261211/logs/assets.log
