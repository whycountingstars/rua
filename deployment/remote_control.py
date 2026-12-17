"""Start/stop/status the task service without putting Unicode paths in cmd files."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection, stream_command  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("start", "stop", "status"))
    args = parser.parse_args()
    script = {
        "start": "remote_start_model.sh",
        "stop": "remote_stop_model.sh",
        "status": "remote_status.sh",
    }[args.action]
    with node_connection() as node:
        return stream_command(
            node, "bash -s", (ROOT / "deployment" / script).read_text(encoding="utf-8")
        )


if __name__ == "__main__":
    raise SystemExit(main())
