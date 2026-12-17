"""Collect task-owned coder evidence and current GPU snapshot without credentials."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection  # noqa: E402


def main():
    dest = ROOT / "deployment/records/coder4b_204"
    dest.mkdir(parents=True, exist_ok=True)
    names = [
        "coder_environment.json",
        "coder_download_complete.json",
        "coder_download.log",
        "coder_setup.log",
        "coder_model.log",
        "coder_requests.jsonl",
        "coder_load.json",
    ]
    with node_connection() as node, node.open_sftp() as sftp:
        for name in names:
            try:
                sftp.get("/home/wangxiaoyu/rua/logs/" + name, str(dest / name))
            except FileNotFoundError:
                print("NOT_YET_PRESENT", name)
        for entry in sftp.listdir_attr("/home/wangxiaoyu/rua/logs"):
            if entry.filename.startswith("coder_replay_"):
                folder = dest / entry.filename
                folder.mkdir(exist_ok=True)
                for name in sftp.listdir("/home/wangxiaoyu/rua/logs/" + entry.filename):
                    if name.endswith(".json"):
                        sftp.get(
                            "/home/wangxiaoyu/rua/logs/" + entry.filename + "/" + name,
                            str(folder / name),
                        )
        stdin, stdout, stderr = node.exec_command(
            "nvidia-smi --query-gpu=index,pci.bus_id,name,memory.used,memory.total,"
            "utilization.gpu --format=csv"
        )
        (dest / "gpu_final.csv").write_bytes(stdout.read())
        assert stdout.channel.recv_exit_status() == 0
    print("COLLECTED", dest)


if __name__ == "__main__":
    main()
