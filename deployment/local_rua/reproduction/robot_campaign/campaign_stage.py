import hashlib
import json
import shlex


def upload_delivery(delivery, remote, names, command, *, connect, execute):
    with connect("207") as client:
        receipt = execute(client, "mkdir -p -- " + shlex.quote(remote))
        if receipt["returncode"]:
            raise RuntimeError(receipt)
        with client.open_sftp() as sftp:
            for name in names:
                sftp.put(str(delivery / name), remote + "/" + name)
        return execute(client, command)


def stage_job(delivery, job, version, *, all_files, remote_code, connect, execute):
    plan = json.loads((delivery / "manifest.json").read_bytes())
    runner = delivery / f"{job}_experiment.py"
    if hashlib.sha256(runner.read_bytes()).hexdigest() != plan["runner_sha256"]:
        raise ValueError(f"{job}_frozen_runner_changed")
    remote = remote_code + f"/{job}_delivery_v{version}"
    name = f"{job}_v{version}"
    script = f"""set -uo pipefail
RC_CODE={shlex.quote(remote_code)}
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
export CUDA_HOME="$RC_ENV/cuda128" PATH="$RC_ENV/cuda128/bin:$PATH"
export LD_LIBRARY_PATH="$RC_ENV/cuda128/lib:${{LD_LIBRARY_PATH:-}}"
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONUNBUFFERED=1
"$RC_ENV/env/bin/python" {shlex.quote(remote + "/" + runner.name)} \\
 --root "$RC_CODE" --delivery {shlex.quote(remote)} \\
 --out "$RC_CODE/overnight_20261212/{name}" \\
 > "$RC_CODE/overnight_20261212/{name}.log" 2>&1
printf '%s\\n' "$?" > "$RC_CODE/overnight_20261212/{name}.exit"
"""
    shell = delivery / f"{name}.sh"
    shell.write_text(script, encoding="utf-8", newline="\n")
    names = [*plan["files_sha256"]] if all_files else [runner.name]
    receipt = upload_delivery(
        delivery,
        remote,
        [*names, "manifest.json", shell.name],
        f"tmux new-session -d -s rua-{job.replace('_', '-')}-v{version}-20261212 "
        + shlex.quote("bash " + remote + "/" + shell.name),
        connect=connect,
        execute=execute,
    )
    (delivery / "stage_receipt.json").write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt))
    if receipt["returncode"]:
        raise RuntimeError(f"{job}_stage_failed")
