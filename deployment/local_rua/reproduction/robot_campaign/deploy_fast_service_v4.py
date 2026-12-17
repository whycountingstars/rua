import base64
import hashlib
import json
from pathlib import Path

from remote_access import REMOTE_CODE, node_connection, run


def main():
    source = Path(__file__).with_name("fast4b_service.py").read_bytes()
    digest = hashlib.sha256(source).hexdigest()
    previous = "d9ea6014f0971aab9da7bd939fbcba41b0069473055d4c4eaf06de463211ec60"
    script = f"""import base64,hashlib,json,pathlib
r=pathlib.Path({REMOTE_CODE!r})
out=r/'overnight_20261212'
if (out/'fast_service_v1').exists():raise ValueError('refuse_upgrade_after_model_start')
p=r/'fast4b_service.py'
old=p.read_bytes()
if hashlib.sha256(old).hexdigest()!={previous!r}:raise ValueError('unexpected_existing_service')
backup=r/'fast4b_service_v3_preserved.py'
if backup.exists() and backup.read_bytes()!=old:raise ValueError('backup_conflict')
backup.write_bytes(old)
new=base64.b64decode({base64.b64encode(source).decode()!r})
if hashlib.sha256(new).hexdigest()!={digest!r}:raise ValueError('upload_integrity')
p.write_bytes(new)
receipt={{'previous_sha256':{previous!r},'new_sha256':{digest!r},
 'model_started':False,'change':'allow_requested_8192_output_no_silent_clamp_and_log_actual_cache_processor'}}
(out/'fast_service_v4_delivery.json').write_text(json.dumps(receipt,indent=2))
print(json.dumps(receipt))
"""
    with node_connection("207") as client:
        receipt = run(client, "python3 -", script)
    output = Path(__file__).resolve().parents[4] / "runs/A_robot_campaign_20261212_v1"
    (output / "fast_service_v4_delivery.receipt.json").write_text(
        json.dumps(receipt, indent=2), encoding="utf-8"
    )
    print(json.dumps(receipt))
    if receipt["returncode"]:
        raise SystemExit(receipt["returncode"])


if __name__ == "__main__":
    main()
