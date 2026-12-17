"""Upload a few task-owned scripts and run an explicitly named remote script."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection, stream_command  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--files", nargs="*", default=[])
    parser.add_argument("--script")
    args = parser.parse_args()
    with node_connection() as node:
        with node.open_sftp() as sftp:
            for name in args.files:
                path = ROOT / "deployment" / name
                sftp.put(str(path), f"/home/wangxiaoyu/rua/{path.name}")
        if args.script:
            code = stream_command(
                node, "bash -s", (ROOT / "deployment" / args.script).read_text(encoding="utf-8")
            )
            raise SystemExit(code)


if __name__ == "__main__":
    main()
