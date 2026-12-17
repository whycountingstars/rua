import argparse
import base64
import io
import json
import shlex
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection, stream_command  # noqa: E402

REMOTE = "/home/wangxiaoyu/rua"
PYTHON = "/mnt/conda/wangxiaoyu/rua/coder-env/bin/python"


def keepalive(node):
    transport = node.get_transport()
    while transport is not None:
        transport.set_keepalive(5)
        transport = getattr(transport.sock, "transport", None)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["metadata", "status", "fetch"])
    parser.add_argument("--node", default="204", choices=["200", "204", "207"])
    parser.add_argument("--remote-dir", default=REMOTE + "/logs/B2_metadata_20261203")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    with node_connection(args.node) as node:
        keepalive(node)
        if args.action == "metadata":
            stream_command(node, "mkdir -p /home/wangxiaoyu/rua/worker_b2")
            with node.open_sftp() as sftp:
                local = ROOT / "deployment/worker_b/b2_metadata.py"
                sftp.put(str(local), REMOTE + "/worker_b2/b2_metadata.py")
            command = (
                "set -eu; . /usr/local/bin/SCI_NET on >/dev/null; "
                f"tmux new-session -d -s rua-B2-metadata-20261203 "
                f"'{PYTHON} -u {REMOTE}/worker_b2/b2_metadata.py "
                f"> {REMOTE}/logs/B2_metadata_console_20261203.log 2>&1'"
            )
            return stream_command(node, command)
        if args.action == "status":
            return stream_command(
                node,
                "date -u; nvidia-smi --query-gpu=index,pci.bus_id,name,memory.used,memory.total "
                "--format=csv; tmux list-sessions; "
                f"tail -n 6 {REMOTE}/logs/B2_metadata_console_20261203.log",
            )
        if not args.out:
            parser.error("fetch requires --out")
        if not args.remote_dir.startswith(REMOTE + "/logs/B2_"):
            parser.error("Only B2 log directories may be fetched")
        script = (
            "import base64,io,tarfile; from pathlib import Path; "
            f"root=Path({args.remote_dir!r}); b=io.BytesIO(); "
            "a=tarfile.open(fileobj=b,mode='w:gz'); "
            "[a.add(p,arcname=p.name) for p in root.iterdir() if p.is_file()]; "
            "a.close(); print(base64.b64encode(b.getvalue()).decode())"
        )
        _, stdout, stderr = node.exec_command("python3 -c " + shlex.quote(script), timeout=60)
        payload = stdout.read()
        error = stderr.read()
        if stdout.channel.recv_exit_status():
            raise RuntimeError(error.decode())
        raw = base64.b64decode(payload)
        args.out.mkdir(parents=True, exist_ok=False)
        (args.out / "evidence.tar.gz").write_bytes(raw)
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as archive:
            for member in archive.getmembers():
                target = args.out / member.name
                if not member.isfile() or not target.resolve().is_relative_to(args.out.resolve()):
                    raise ValueError("Unexpected archive member")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.extractfile(member).read())
        print(json.dumps(dict(fetched=str(args.out))))


if __name__ == "__main__":
    raise SystemExit(main())
