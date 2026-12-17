import hashlib
import json
import tarfile
from pathlib import Path

from remote_access import REMOTE_CODE, node_connection, run


def main():
    project = Path(__file__).resolve().parents[4]
    output = project / "runs/A_robot_campaign_20261212_v1"
    archive = project / "runs/B_logiv_delivery_20261212_v1/B_logiv_execution_20261212_v1.tar.gz"
    expected = "55a855c7d19ff33d7c4fb7ddbf1cd7e08b47920a88cb8606c3c7e74640c72d31"
    if hashlib.sha256(archive.read_bytes()).hexdigest() != expected:
        raise ValueError("B_logiv_delivery_hash_mismatch")
    source_archive = output / "previous_pilot_sources.tar.gz"
    with tarfile.open(source_archive) as handle:
        for member in handle.getmembers():
            if not member.isfile():
                continue
            target = (output / "previous_pilot_sources" / member.name).resolve()
            if not target.is_relative_to((output / "previous_pilot_sources").resolve()):
                raise ValueError("archive_escape")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(handle.extractfile(member).read())
    sources = ["measured_entry.py", "resident_experiment.py"]
    receipts = []
    with node_connection("207") as client:
        with client.open_sftp() as sftp:
            for name in sources:
                local = Path(__file__).parent / name
                destination = REMOTE_CODE + "/" + name
                sftp.put(str(local), destination)
                receipts.append(
                    dict(path=destination, sha256=hashlib.sha256(local.read_bytes()).hexdigest())
                )
            sftp.put(str(archive), REMOTE_CODE + "/overnight_20261212/B_logiv_execution.tar.gz")
        command = (
            f"cd {REMOTE_CODE}/overnight_20261212 && mkdir logiv_delivery && "
            "tar -xzf B_logiv_execution.tar.gz -C logiv_delivery && "
            "find logiv_delivery -maxdepth 2 -type f | head -n 12"
        )
        result = run(client, command)
        receipts.append(result)
    (output / "stage_tools.json").write_text(json.dumps(receipts, indent=2), encoding="utf-8")
    print(json.dumps(receipts))


if __name__ == "__main__":
    main()
