"""Resolve public HF redirects on workstation; pass transient URLs over SSH stdin.

No user credential is used or copied. Signed public CDN redirects stay in process
memory and a task-only FIFO, not the repository or persistent configuration.
"""

import argparse
import json
import shlex
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection, stream_command  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--node", choices=["200", "204", "207"], default="200")
    args = parser.parse_args()
    manifest = json.loads((Path(__file__).parent / "manifest.json").read_text())
    urls = {}
    for item in manifest["files"]:
        if item["size"] < 32_000_000:
            continue
        request = urllib.request.Request(
            f"https://huggingface.co/{manifest['repo']}/resolve/{manifest['revision']}/{item['name']}"
            f"?download=true&rua_refresh={int(time.time())}",
            method="HEAD",
        )
        with urllib.request.urlopen(request, timeout=60) as response:
            urls[item["name"]] = response.geturl()
    if not args.download:
        script = """import json, subprocess, concurrent.futures
urls=json.loads(URLS)
def probe(pair):
 name,url=pair
 r=subprocess.run(['curl','-q','-sSL','--range','0-1023','--connect-timeout','10',
 '--max-time','35','-o','/dev/null','-w',
 'status=%{http_code} bytes=%{size_download} time=%{time_total}',url],
 capture_output=True,text=True)
 print(name,r.returncode,r.stdout,flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
 list(pool.map(probe,urls.items()))
""".replace("URLS", repr(json.dumps(urls)))
        with node_connection(args.node) as node:
            return stream_command(
                node, "bash -lc '. /usr/local/bin/SCI_NET on >/dev/null; python3 -'", script
            )
    # FIFO rendezvous permits a named tmux owner and keeps transient URLs off disk.
    fifo = "/mnt/conda/wangxiaoyu/rua/tmp/coder_public_urls.fifo"
    start_script = f"""set -eu
if tmux has-session -t rua-coder-download 2>/dev/null; then
 echo DOWNLOAD_ALREADY_RUNNING; exit 2
fi
test ! -e {fifo}
mkfifo -m 600 {fifo}
tmux new-session -d -s rua-coder-download \\
 '. /usr/local/bin/SCI_NET on >/dev/null; \\
 python3 -u /home/wangxiaoyu/rua/download_coder.py --urls-fifo {fifo} \\
 >> /home/wangxiaoyu/rua/logs/coder_download.log 2>&1'
"""
    with node_connection(args.node) as node:
        code = stream_command(node, "bash -s", start_script)
        if code:
            return code
        stdin, stdout, stderr = node.exec_command("cat > " + shlex.quote(fifo), timeout=30)
        stdin.write(json.dumps(urls))
        stdin.flush()
        stdin.channel.shutdown_write()
        code = stdout.channel.recv_exit_status()
        print("PUBLIC_CDN_URLS_SENT_TO_DOWNLOAD_OWNER", len(urls))
        return code


if __name__ == "__main__":
    raise SystemExit(main())
