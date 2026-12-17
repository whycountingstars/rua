import argparse
import json
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).absolute().parents[4]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection  # noqa: E402

REMOTE_CODE = "/home/wangxiaoyu/rua/robot_campaign_20261211"
REMOTE_ENV = "/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211"


def run(client, command, payload=None):
    stdin, stdout, stderr = client.exec_command(command)
    if payload is not None:
        stdin.write(payload)
        stdin.flush()
    stdin.channel.shutdown_write()
    output, error = (
        stdout.read().decode("utf-8", errors="replace"),
        stderr.read().decode("utf-8", errors="replace"),
    )
    return dict(returncode=stdout.channel.recv_exit_status(), stdout=output, stderr=error)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--node", default="204")
    parser.add_argument("--script", type=Path)
    parser.add_argument("--upload", type=Path)
    parser.add_argument("--download")
    parser.add_argument("--destination")
    parser.add_argument("--command-file", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    with node_connection(args.node) as client:
        if args.download:
            local = Path(args.destination)
            local.parent.mkdir(parents=True, exist_ok=True)
            with client.open_sftp() as sftp:
                sftp.get(args.download, str(local))
            receipt = dict(returncode=0, downloaded=args.download, destination=str(local))
        elif args.upload:
            parent = str(Path(args.destination).parent).replace("\\", "/")
            receipt = run(client, "mkdir -p -- " + shlex.quote(parent))
            if receipt["returncode"]:
                raise RuntimeError(receipt)
            with client.open_sftp() as sftp:
                sftp.put(str(args.upload), args.destination)
            receipt = dict(returncode=0, uploaded=str(args.upload), destination=args.destination)
        elif args.script:
            receipt = run(client, "bash -s", args.script.read_text("utf-8"))
        else:
            receipt = run(client, args.command_file.read_text("utf-8"))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(receipt, ensure_ascii=False), flush=True)
    if receipt["returncode"]:
        raise SystemExit(receipt["returncode"])


if __name__ == "__main__":
    main()
