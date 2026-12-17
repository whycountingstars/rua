import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection, stream_command  # noqa: E402

REMOTE = "/home/wangxiaoyu/rua"
RUN = REMOTE + "/logs/B_20261203_r3"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=[
            "stage",
            "deploy",
            "start",
            "status",
            "collect",
            "stop",
            "visual",
            "perf",
            "fetch-visual",
            "original",
        ],
    )
    parser.add_argument("--run-name", default="B_20261203_r3")
    args = parser.parse_args()
    if not args.run_name.startswith("B_") or not args.run_name.replace("_", "").isalnum():
        parser.error("run-name must start B_ and contain only letters/digits/underscores")
    with node_connection("207") as node:
        transport = node.get_transport()
        while transport is not None:
            transport.set_keepalive(5)
            transport = getattr(transport.sock, "transport", None)
        if args.action in {"stage", "deploy"}:
            stream_command(node, "mkdir -p /home/wangxiaoyu/rua/worker_b")
            with node.open_sftp() as sftp:
                paths = [ROOT / "deployment/coder4b" / n for n in ("serve_coder.py", "protocol.py")]
                paths += list((ROOT / "deployment/worker_b").glob("*.sh"))
                for path in paths:
                    sftp.put(str(path), REMOTE + "/worker_b/" + path.name)
            if args.action == "deploy":
                return 0
            return stream_command(
                node,
                "sha256sum /home/wangxiaoyu/rua/checkpoints/coder4b/model.safetensors "
                "/home/wangxiaoyu/rua/checkpoints/coder4b/model-extra-00001.safetensors",
            )
        if args.action == "start":
            return stream_command(
                node, "bash /home/wangxiaoyu/rua/worker_b/start.sh " + args.run_name
            )
        if args.action == "original":
            with node.open_sftp() as sftp:
                for local, name in [
                    (ROOT / "deployment/worker_b/node_original.py", "node_original.py"),
                    (
                        ROOT / "runs/B_plan_20261203/original_guard.json.gz",
                        "original_guard.json.gz",
                    ),
                ]:
                    sftp.put(str(local), REMOTE + "/worker_b/" + name)
            return stream_command(
                node,
                "tmux new-session -d -s rua-B-original-20261203 "
                "'/mnt/conda/wangxiaoyu/rua/coder-env/bin/python -u "
                "/home/wangxiaoyu/rua/worker_b/node_original.py "
                "> /home/wangxiaoyu/rua/logs/B_original_console_20261203.log 2>&1'",
            )
        if args.action == "perf":
            with node.open_sftp() as sftp:
                sftp.put(
                    str(ROOT / "deployment/worker_b/node_performance.py"),
                    REMOTE + "/worker_b/node_performance.py",
                )
            return stream_command(
                node,
                "tmux new-session -d -s rua-B-perf-20261203 "
                "'/mnt/conda/wangxiaoyu/rua/coder-env/bin/python -u "
                "/home/wangxiaoyu/rua/worker_b/node_performance.py "
                "> /home/wangxiaoyu/rua/logs/B_perf_console_20261203.log 2>&1'",
            )
        if args.action == "visual":
            with node.open_sftp() as sftp:
                for local, name in [
                    (ROOT / "deployment/worker_b/node_run.py", "node_run.py"),
                    (ROOT / "runs/B_plan_20261203/visual_bundle.json.gz", "visual_bundle.json.gz"),
                ]:
                    sftp.put(str(local), REMOTE + "/worker_b/" + name)
            return stream_command(
                node,
                "tmux new-session -d -s rua-B-visual-20261203 "
                "'/mnt/conda/wangxiaoyu/rua/coder-env/bin/python -u "
                "/home/wangxiaoyu/rua/worker_b/node_run.py "
                "--jobs /home/wangxiaoyu/rua/worker_b/visual_bundle.json.gz "
                "--out /home/wangxiaoyu/rua/logs/B_visual_20261203 "
                "> /home/wangxiaoyu/rua/logs/B_visual_console_20261203.log 2>&1'",
            )
        if args.action == "status":
            return stream_command(
                node,
                f"tail -n 10 {RUN}/model.log; curl -q --noproxy '*' -sS --max-time 3 "
                "http://127.0.0.1:18839/health; "
                "nvidia-smi --query-gpu=index,memory.used,utilization.gpu --format=csv; "
                "tail -n 3 /home/wangxiaoyu/rua/logs/B_visual_console_20261203.log",
            )
        if args.action == "stop":
            return stream_command(node, "bash /home/wangxiaoyu/rua/worker_b/stop.sh")
        if args.action == "fetch-visual":
            out = ROOT / "runs/B_visual_20261203"
            out.mkdir(exist_ok=False)
            with node.open_sftp() as sftp:
                for name in ("predictions.jsonl", "health.json", "complete.json"):
                    sftp.get(REMOTE + "/logs/B_visual_20261203/" + name, str(out / name))
            return 0
        with node.open_sftp() as sftp:
            for remote, out in [
                (RUN, ROOT / "deployment/records/B_207_20261203"),
                (REMOTE + "/logs/B_performance_20261203", ROOT / "runs/B_nodeperformance_20261203"),
                (REMOTE + "/logs/B_20261203", ROOT / "deployment/records/B_207_failed1_20261203"),
                (
                    REMOTE + "/logs/B_20261203_r2",
                    ROOT / "deployment/records/B_207_failed2_20261203",
                ),
            ]:
                out.mkdir(parents=True, exist_ok=True)
                for name in sftp.listdir(remote):
                    if name.endswith((".json", ".jsonl", ".log", ".csv")):
                        dest = out / name
                        if dest.exists():
                            raise FileExistsError(dest)
                        sftp.get(remote + "/" + name, str(dest))
        print(json.dumps(dict(collected=str(out))))


if __name__ == "__main__":
    raise SystemExit(main())
