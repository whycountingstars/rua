import shlex

from b2_manage import PYTHON, REMOTE, ROOT, keepalive, node_connection, stream_command


def main():
    with node_connection("204") as node:
        keepalive(node)
        with node.open_sftp() as sftp:
            sftp.put(
                str(ROOT / "deployment/worker_b/b2_weight_compare.py"),
                REMOTE + "/worker_b2/b2_weight_compare.py",
            )
        command = (
            f'export CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=2; '
            f"timeout 600 {PYTHON} -u {REMOTE}/worker_b2/b2_weight_compare.py "
            f"> {REMOTE}/logs/B2_weight_compare_console_20261203.log 2>&1"
        )
        return stream_command(
            node,
            "test -f " + REMOTE + "/logs/B2_download_20261203_final/complete.json && "
            "tmux new-session -d -s rua-B2-weight-20261203 " + shlex.quote(command),
        )


if __name__ == "__main__":
    raise SystemExit(main())
