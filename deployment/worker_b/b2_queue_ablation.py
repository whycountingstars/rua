import argparse
import shlex

from b2_manage import PYTHON, REMOTE, ROOT, keepalive, node_connection, stream_command


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["coder", "base"], required=True)
    parser.add_argument("--after", required=True)
    parser.add_argument("--job", required=True)
    args = parser.parse_args()
    for name in (args.after, args.job):
        if not name.startswith("B2_") or not name.replace("_", "").isalnum():
            parser.error("Expected B2 job identifiers")
    run = REMOTE + "/logs/" + args.job
    after = REMOTE + "/logs/" + args.after + "/output"
    with node_connection("207") as node:
        keepalive(node)
        with node.open_sftp() as sftp:
            for name in ["b2_ablation.py", "b2_gpu.py"]:
                sftp.put(str(ROOT / "deployment/worker_b" / name), REMOTE + "/worker_b2/" + name)
        command = (
            f"env CUDA_VISIBLE_DEVICES=0 OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 "
            f"MKL_NUM_THREADS=4 TOKENIZERS_PARALLELISM=false timeout 1800 "
            f"{PYTHON} -u {REMOTE}/worker_b2/b2_ablation.py --mode {args.mode} "
            f"--out {run}/output --after {after} > {run}/console.log 2>&1"
        )
        script = (
            f"test ! -e {run}\nmkdir {run}\n"
            f"tmux new-session -d -s rua-{args.job} {shlex.quote(command)}\n"
        )
        return stream_command(node, "bash -s", script)


if __name__ == "__main__":
    raise SystemExit(main())
