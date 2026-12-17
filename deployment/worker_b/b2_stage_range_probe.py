import json
import time
import urllib.request

from b2_manage import PYTHON, REMOTE, ROOT, keepalive, node_connection


def main():
    manifest = json.loads((ROOT / "runs/B2_base_metadata_20261203/manifest.json").read_text())
    urls = {}
    for item in manifest["files"]:
        if item["name"].endswith(".safetensors"):
            request = urllib.request.Request(
                f"https://huggingface.co/{manifest['repo']}/resolve/{manifest['revision']}/"
                f"{item['name']}?download=true&refresh={time.time_ns()}",
                method="HEAD",
            )
            with urllib.request.urlopen(request, timeout=60) as response:
                urls[item["name"]] = response.geturl()
    with node_connection("204") as node:
        keepalive(node)
        with node.open_sftp() as sftp:
            sftp.put(
                str(ROOT / "deployment/worker_b/b2_range_diagnostic.py"),
                REMOTE + "/worker_b2/b2_range_diagnostic.py",
            )
        stdin, stdout, stderr = node.exec_command(
            PYTHON + " -u " + REMOTE + "/worker_b2/b2_range_diagnostic.py", timeout=180
        )
        stdin.write(json.dumps(urls))
        stdin.flush()
        stdin.channel.shutdown_write()
        for line in stdout:
            print(line, end="", flush=True)
        error = stderr.read().decode()
        if error:
            print(error)
        return stdout.channel.recv_exit_status()


if __name__ == "__main__":
    raise SystemExit(main())
