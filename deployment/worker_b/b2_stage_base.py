import argparse
import io
import json
import shlex
import tarfile
import time
import urllib.request

from b2_manage import PYTHON, REMOTE, ROOT, keepalive, node_connection, stream_command


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--node", default="204")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--run-name")
    args = parser.parse_args()
    metadata = ROOT / "runs/B2_base_metadata_20261203"
    manifest = json.loads((metadata / "manifest.json").read_text())
    urls = {}
    for item in manifest["files"]:
        if item["name"].endswith(".safetensors"):
            request = urllib.request.Request(
                f"https://huggingface.co/{manifest['repo']}/resolve/{manifest['revision']}/"
                f"{item['name']}?download=true&refresh={int(time.time())}",
                method="HEAD",
            )
            with urllib.request.urlopen(request, timeout=60) as response:
                urls[item["name"]] = response.geturl()
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for p in metadata.iterdir():
            if p.is_file() and p.name != "evidence.tar.gz":
                archive.add(p, arcname="base_metadata/" + p.name)
        archive.add(ROOT / "deployment/coder4b/download_coder.py", arcname="range_download.py")
        archive.add(ROOT / "deployment/worker_b/b2_download.py", arcname="b2_download.py")
    with node_connection(args.node) as node:
        keepalive(node)
        stream_command(node, f"mkdir -p {REMOTE}/worker_b2")
        if args.resume:
            with node.open_sftp() as sftp:
                sftp.put(
                    str(ROOT / "deployment/worker_b/b2_download.py"),
                    REMOTE + "/worker_b2/b2_download.py",
                )
        else:
            stdin, stdout, stderr = node.exec_command(
                f"tar xzf - -C {REMOTE}/worker_b2", timeout=90
            )
            stdin.channel.sendall(buffer.getvalue())
            stdin.channel.shutdown_write()
            if stdout.channel.recv_exit_status():
                raise RuntimeError(stderr.read().decode())
        name = args.run_name or (
            "B2_download_20261203_r2" if args.resume else "B2_download_20261203"
        )
        if not name.startswith("B2_download_") or not name.replace("_", "").isalnum():
            parser.error("Expected B2_download_ identifier")
        fifo = "/mnt/conda/wangxiaoyu/rua/tmp/" + name + "_urls.fifo"
        command = (
            f"timeout --signal=TERM --kill-after=20s 1800 {PYTHON} -u "
            f"{REMOTE}/worker_b2/b2_download.py {fifo} {REMOTE}/logs/{name} "
            f"> {REMOTE}/logs/{name}_console.log 2>&1"
        )
        script = f"""set -eu
test ! -e {fifo}
test ! -e {REMOTE}/logs/{name}
mkfifo -m 600 {fifo}
tmux new-session -d -s rua-{name} {shlex.quote(command)}
"""
        status = stream_command(node, "bash -s", script)
        if status:
            return status
        stdin, stdout, stderr = node.exec_command("cat > " + shlex.quote(fifo), timeout=30)
        stdin.write(json.dumps(urls))
        stdin.flush()
        stdin.channel.shutdown_write()
        result = stdout.channel.recv_exit_status()
        print("B2_PUBLIC_URLS_PASSED_IN_MEMORY", len(urls), "metadata_bytes", buffer.tell())
        return result


if __name__ == "__main__":
    raise SystemExit(main())
