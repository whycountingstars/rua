import argparse
from pathlib import Path

from b2_manage import ROOT, keepalive, node_connection


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--node", choices=["200", "204", "207"], default="207")
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    with node_connection(args.node) as node:
        keepalive(node)
        stdin, stdout, stderr = node.exec_command("bash -s", timeout=60)
        stdin.write((ROOT / "deployment/worker_b/b3_probe.sh").read_text())
        stdin.channel.shutdown_write()
        output = stdout.read().decode()
        errors = stderr.read().decode()
        status = stdout.channel.recv_exit_status()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(output + "\nSTDERR\n" + errors, encoding="utf-8")
    print(output)
    if status:
        raise RuntimeError(errors)


if __name__ == "__main__":
    main()
