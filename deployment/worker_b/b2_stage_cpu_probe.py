import shlex

from b2_manage import PYTHON, REMOTE, ROOT, keepalive, node_connection, stream_command


def main():
    with node_connection("204") as node:
        keepalive(node)
        with node.open_sftp() as sftp:
            for name in ["b2_cpu_probe.py", "b2_gpu.py"]:
                sftp.put(str(ROOT / "deployment/worker_b" / name), REMOTE + "/worker_b2/" + name)
        command = (
            f'export CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=2; '
            f"timeout 120 {PYTHON} -u {REMOTE}/worker_b2/b2_cpu_probe.py "
            f"> {REMOTE}/logs/B2_cpu_processor_console_20261203.log 2>&1"
        )
        return stream_command(
            node, "tmux new-session -d -s rua-B2-cpu-processor " + shlex.quote(command)
        )


if __name__ == "__main__":
    raise SystemExit(main())
