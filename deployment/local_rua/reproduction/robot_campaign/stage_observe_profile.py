import argparse
import hashlib
import json
import shlex
from pathlib import Path

from remote_access import REMOTE_CODE, node_connection, run


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--attempt", type=int, default=2)
    args = parser.parse_args()
    if not 1 <= args.attempt <= 9:
        raise ValueError("invalid_profile_attempt")
    project = Path(__file__).resolve().parents[4]
    profiler = project / "deployment/reproduction_b/robot_campaign/profile_observe_phases.py"
    digest = hashlib.sha256(profiler.read_bytes()).hexdigest()
    remote_profiler = REMOTE_CODE + "/profile_observe_phases.py"
    script = f"""
set -euo pipefail
RC_CODE={shlex.quote(REMOTE_CODE)}
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
RC_OUT="$RC_CODE/overnight_20261212/observe_profile_v{args.attempt}"
export CUDA_HOME="$RC_ENV/cuda128" PATH="$RC_ENV/cuda128/bin:$PATH"
export LD_LIBRARY_PATH="$RC_ENV/cuda128/lib:${{LD_LIBRARY_PATH:-}}"
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONUNBUFFERED=1
mkdir "$RC_OUT"
cd "$RC_CODE"
"$RC_ENV/env/bin/python" - <<'PY'
import hashlib,json,pathlib,subprocess
uuid='GPU-4adf067f-bd30-4574-7589-70f416641e1c'
p=pathlib.Path({remote_profiler!r})
if hashlib.sha256(p.read_bytes()).hexdigest()!={digest!r}:
 raise ValueError('profiler_source_changed')
memory=subprocess.check_output(['nvidia-smi','-i',uuid,'--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True)
processes=subprocess.check_output(['nvidia-smi','--query-compute-apps=gpu_uuid,pid','--format=csv,noheader'],text=True)
if int(memory)>256 or any(x.startswith(uuid) for x in processes.splitlines()):
 raise RuntimeError('profile_GPU_not_free')
print(json.dumps({{'uuid':uuid,'memory':memory,'compute':processes,'profiler_sha256':{digest!r}}}))
PY
"$RC_ENV/env/bin/python" "$RC_CODE/compile_once_entry.py" prepare \
 --source "$RC_CODE/sources/B_CompileOnce" --tarball "$RC_CODE/robotwin-official-6dde571.tar.gz" \
 --assets "$RC_CODE/assets" --work-root "$RC_OUT/work" --skill move_can_pot_d885e5 --seeds 110001
RC_LAYOUT="$RC_CODE/overnight_20261212/baseline_v1/move_can_pot_d885e5/campaign/splits"
cp "$RC_LAYOUT/110001.json" "$RC_OUT/work/campaign/splits/110001.json"
"$RC_ENV/env/bin/python" "$RC_CODE/profile_observe_phases.py" --bridge "$RC_CODE" \
 --work-root "$RC_OUT/work" --clip-path "$RC_CODE/downloads/ViT-B-32.pt" \
 --device-uuid GPU-4adf067f-bd30-4574-7589-70f416641e1c --seed 110001 --out "$RC_OUT/phases"
"""
    output = project / "runs/A_robot_campaign_20261212_v1"
    job = output / f"observe_profile_job_v{args.attempt}.sh"
    job.write_text(script, encoding="utf-8", newline="\n")
    with node_connection("207") as client:
        with client.open_sftp() as sftp:
            sftp.put(str(profiler), remote_profiler)
            sftp.put(str(job), REMOTE_CODE + "/" + job.name)
        result = run(
            client,
            f"tmux new-session -d -s rua-observe-profile-v{args.attempt}-20261212 "
            + shlex.quote(
                "bash "
                + REMOTE_CODE
                + "/"
                + job.name
                + " > "
                + REMOTE_CODE
                + f"/overnight_20261212/observe_profile_v{args.attempt}.log 2>&1"
            ),
        )
    (output / f"observe_profile_stage_v{args.attempt}.json").write_text(
        json.dumps(result, indent=2)
    )
    print(json.dumps(result))
    if result["returncode"]:
        raise RuntimeError("profile_launch_failed")


if __name__ == "__main__":
    main()
