"""Transient public CDN probe without disclosing signed redirect URLs."""

import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection, stream_command  # noqa: E402


def main():
    req = urllib.request.Request(
        "https://huggingface.co/DAGroup-PKU/PyRUA-Lean-Coder-v0.1-4B/resolve/0f8014190d645392e9da2859f087e7b200849935/model.safetensors",
        method="HEAD",
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        url = response.geturl()
    script = """import concurrent.futures,json,subprocess,sys,os
sys.path.insert(0,'/home/wangxiaoyu/rua')
from download_coder import route_environment
url=json.loads(URL)
envs={route:route_environment(route) for route in ('us1','us2','us3')}
def probe(route):
 env=envs[route]
 from urllib.parse import urlsplit
 p=urlsplit(env.get('https_proxy',''))
 args=['curl','-q','-sSL','--range','0-1048575','--connect-timeout','5','--max-time','20',
 '-o','/dev/null','-w','status=%{http_code} bytes=%{size_download} time=%{time_total}',url]
 r=subprocess.run(args,env=env,capture_output=True,text=True)
 print(route,p.hostname,p.port,r.stdout,flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool: list(pool.map(probe,envs))
""".replace("URL", repr(json.dumps(url)))
    with node_connection("200") as node:
        return stream_command(node, "python3 -", script)


if __name__ == "__main__":
    raise SystemExit(main())
