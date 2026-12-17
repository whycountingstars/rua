import hashlib
import json
from pathlib import Path

from remote_access import REMOTE_CODE, node_connection


def main():
    names = [
        "run_logiv_prepared.py",
        "projection_entry.py",
        "projection_contracts.json",
        "projection_experiment.py",
    ]
    records = []
    with node_connection("207") as client:
        with client.open_sftp() as sftp:
            for name in names:
                local = Path(__file__).parent / name
                remote = REMOTE_CODE + "/" + name
                sftp.put(str(local), remote)
                with sftp.open(remote, "rb") as handle:
                    actual = hashlib.sha256(handle.read()).hexdigest()
                expected = hashlib.sha256(local.read_bytes()).hexdigest()
                if actual != expected:
                    raise ValueError("uploaded_source_hash_mismatch:" + name)
                records.append(dict(name=name, sha256=actual, verified=True))
    output = Path(__file__).resolve().parents[4] / "runs/A_robot_campaign_20261212_v1"
    (output / "upload_projection_tools.json").write_text(json.dumps(records, indent=2))
    print(json.dumps(records))


if __name__ == "__main__":
    main()
