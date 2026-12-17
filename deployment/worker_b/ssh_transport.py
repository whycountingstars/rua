import json
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "远程算力"))
from remote_207 import node_connection  # noqa: E402, F401

BRIDGE = """
import json,sys,urllib.request,urllib.error
body=json.load(sys.stdin)
request=urllib.request.Request('http://127.0.0.1:18839/v1/chat/completions',
    data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
try:
    with opener.open(request,timeout=120) as response:
        print(json.dumps([response.status,json.load(response)]))
except urllib.error.HTTPError as exc:
    print(json.dumps([exc.code,json.loads(exc.read())]))
"""


def make_transport(node):
    def transport(url, body, timeout_s):
        command = "/mnt/conda/wangxiaoyu/rua/coder-env/bin/python -c " + shlex.quote(BRIDGE)
        stdin, stdout, stderr = node.exec_command(command, timeout=timeout_s)
        stdin.write(json.dumps(body))
        stdin.flush()
        stdin.channel.shutdown_write()
        result = stdout.read().decode()
        errors = stderr.read().decode()
        if stdout.channel.recv_exit_status() != 0:
            raise RuntimeError(errors[-2000:])
        code, payload = json.loads(result)
        return code, payload

    return transport
