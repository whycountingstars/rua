import argparse
import hashlib
import json
import shlex
import tarfile
import time
from pathlib import Path

from remote_access import REMOTE_CODE, node_connection, run


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--metadata-only", action="store_true")
    parser.add_argument("--visuals-only", action="store_true")
    args = parser.parse_args()
    if args.metadata_only and args.visuals_only:
        raise ValueError("choose_one_snapshot_mode")
    output = Path(__file__).resolve().parents[4] / "runs/A_robot_campaign_20261212_v1"
    script = Path(__file__).with_name("collect_overnight_snapshot.sh").read_text("utf-8")
    if args.metadata_only:
        script = "export RUA_SNAPSHOT_METADATA_ONLY=1\n" + script
    if args.visuals_only:
        script = "export RUA_SNAPSHOT_VISUALS_ONLY=1\n" + script
    with node_connection("207") as client:
        result = run(client, "bash -s", script)
        if result["returncode"]:
            raise RuntimeError(result)
        receipt = json.loads(result["stdout"])
        path = output / Path(receipt["archive"]).name
    (output / (path.name + ".receipt.json")).write_text(
        json.dumps(receipt, indent=2), encoding="utf-8"
    )
    for attempt in range(30):
        try:
            offset = path.stat().st_size if path.exists() else 0
            if offset == receipt["bytes"]:
                break
            with node_connection("207") as client:
                client.get_transport().set_keepalive(15)
                script = (
                    f"import pathlib,sys;f=pathlib.Path({receipt['archive']!r}).open('rb');"
                    f"f.seek({offset});"
                    "exec('while b:=f.read(262144):sys.stdout.buffer.write(b)')"
                )
                stdin, stdout, stderr = client.exec_command(
                    "python3 -c " + shlex.quote(script), timeout=180
                )
                stdin.channel.shutdown_write()
                with path.open("ab") as target:
                    while True:
                        data = stdout.read(262144)
                        if not data:
                            break
                        target.write(data)
                        target.flush()
                error = stderr.read().decode()
                if stdout.channel.recv_exit_status():
                    raise RuntimeError(error)
            if path.stat().st_size != receipt["bytes"]:
                raise ValueError("incomplete_snapshot_transfer")
            break
        except Exception as exc:
            print(json.dumps(dict(attempt=attempt, error=type(exc).__name__)), flush=True)
            if attempt == 29:
                raise
            time.sleep(min(30, 2 * (attempt + 1)))
    if hashlib.sha256(path.read_bytes()).hexdigest() != receipt["sha256"]:
        raise ValueError("snapshot_archive_integrity")
    destination = (
        output.parents[0]
        / "rc1212"
        / path.name.removesuffix(".tar.gz")
        .replace("snapshot_20261212T", "s")
        .replace("_metadata", "m")
        .replace("_visuals", "v")
    )
    destination.parent.mkdir(exist_ok=True)
    destination.mkdir(exist_ok=False)
    with tarfile.open(path) as archive:
        for member in archive.getmembers():
            target = (destination / member.name).resolve()
            if not member.isfile() or not target.is_relative_to(destination.resolve()):
                raise ValueError("snapshot_unexpected_member")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.extractfile(member).read())
    manifest = json.loads((destination / "manifest.json").read_bytes())
    for item in manifest["files"]:
        target = destination / item["path"]
        if (
            target.stat().st_size != item["bytes"]
            or hashlib.sha256(target.read_bytes()).hexdigest() != item["sha256"]
        ):
            raise ValueError("snapshot_member_integrity:" + item["path"])
    receipt.update(
        destination=str(destination), all_file_hashes_verified=True, remote_root=REMOTE_CODE
    )
    latest = "latest_metadata_snapshot.json" if args.metadata_only else "latest_snapshot.json"
    if args.visuals_only:
        latest = "latest_visuals_snapshot.json"
    (output / latest).write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps(receipt))


if __name__ == "__main__":
    main()
