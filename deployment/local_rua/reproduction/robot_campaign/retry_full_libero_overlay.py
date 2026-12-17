import argparse
import hashlib
import json
import shlex
from pathlib import Path

from remote_access import REMOTE_CODE, node_connection, run


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--attempt", type=int, default=3)
    args = parser.parse_args()
    if not 2 <= args.attempt <= 9:
        raise ValueError("invalid_retry_attempt")
    source = Path(__file__).with_name("build_fast_libero_overlay.py")
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    script = f"""
set -euo pipefail
RC_CODE={shlex.quote(REMOTE_CODE)}
RC_OUT="$RC_CODE/overnight_20261212"
python3 - <<'PY'
import hashlib,pathlib
r=pathlib.Path({REMOTE_CODE!r})
p=r/'build_fast_libero_overlay.py'
if hashlib.sha256(p.read_bytes()).hexdigest()!={digest!r}:raise ValueError('builder_upload_changed')
failed=r/'overnight_20261212/fast_libero_overlay_v1'
preserved=r/'overnight_20261212/fast_libero_overlay_v1_failed_attempt{args.attempt - 1}'
failed.rename(preserved)
PY
RC_BUILD_LOG="$RC_OUT/fast_libero_overlay_build_v{args.attempt}"
python3 "$RC_CODE/build_fast_libero_overlay.py" > "$RC_BUILD_LOG.log" 2>&1
printf '0\\n' > "$RC_BUILD_LOG.exit"
bash "$RC_CODE/probe_fast_original_sim_v4.sh" > "$RC_OUT/fast_original_sim_probe_v4.log" 2>&1
printf '%s\\n' "$?" > "$RC_OUT/fast_original_sim_probe_v4.exit"
"""
    output = Path(__file__).resolve().parents[4] / "runs/A_robot_campaign_20261212_v1"
    path = output / f"retry_full_libero_overlay_v{args.attempt}.sh"
    path.write_text(script, encoding="utf-8", newline="\n")
    with node_connection("207") as client:
        with client.open_sftp() as sftp:
            sftp.put(str(source), REMOTE_CODE + "/" + source.name)
            sftp.put(str(path), REMOTE_CODE + "/" + path.name)
        receipt = run(
            client,
            f"tmux new-session -d -s rua-full-libero-overlay-v{args.attempt}-20261212 "
            + shlex.quote(
                "bash "
                + REMOTE_CODE
                + "/"
                + path.name
                + " > "
                + REMOTE_CODE
                + f"/overnight_20261212/full_overlay_retry_v{args.attempt}.log 2>&1"
            ),
        )
    (output / f"full_overlay_retry_v{args.attempt}.receipt.json").write_text(
        json.dumps(receipt, indent=2)
    )
    print(json.dumps(receipt))
    if receipt["returncode"]:
        raise RuntimeError("overlay_retry_launch_failed")


if __name__ == "__main__":
    main()
