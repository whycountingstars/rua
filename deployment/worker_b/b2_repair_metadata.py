import base64
import hashlib
import json
import shlex

from b2_manage import PYTHON, REMOTE, ROOT, keepalive, node_connection


def main():
    folder = ROOT / "runs/B2_base_metadata_20261203"
    manifest = json.loads((folder / "manifest.json").read_text())
    with node_connection("204") as node:
        keepalive(node)
        for item in manifest["files"]:
            if item["name"].endswith(".safetensors"):
                continue
            raw = (folder / item["name"]).read_bytes()
            expected = hashlib.sha256(raw).hexdigest()
            script = (
                "import sys,base64,hashlib;from pathlib import Path; "
                f"p=Path({REMOTE + '/worker_b2/base_metadata/' + item['name']!r}); "
                "raw=base64.b64decode(sys.stdin.read()); "
                f"assert hashlib.sha256(raw).hexdigest()=={expected!r}; "
                "p.write_bytes(raw); "
                "print(p.name,len(raw),hashlib.sha256(p.read_bytes()).hexdigest())"
            )
            stdin, stdout, stderr = node.exec_command(
                PYTHON + " -c " + shlex.quote(script), timeout=60
            )
            stdin.write(base64.b64encode(raw).decode())
            stdin.flush()
            stdin.channel.shutdown_write()
            response = stdout.read().decode()
            error = stderr.read().decode()
            if stdout.channel.recv_exit_status():
                raise RuntimeError(error)
            print(response, end="", flush=True)


if __name__ == "__main__":
    main()
