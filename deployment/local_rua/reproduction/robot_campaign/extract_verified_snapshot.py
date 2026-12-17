import argparse
import hashlib
import json
import tarfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    receipt = json.loads(Path(str(args.archive) + ".receipt.json").read_bytes())
    if hashlib.sha256(args.archive.read_bytes()).hexdigest() != receipt["sha256"]:
        raise ValueError("snapshot_archive_sha_mismatch")
    args.out.mkdir(parents=True, exist_ok=False)
    with tarfile.open(args.archive) as archive:
        for member in archive:
            target = (args.out / member.name).resolve()
            if not member.isfile() or not target.is_relative_to(args.out.resolve()):
                raise ValueError("unexpected_member:" + member.name)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.extractfile(member).read())
    manifest = json.loads((args.out / "manifest.json").read_bytes())
    for row in manifest["files"]:
        target = args.out / row["path"]
        if (
            target.stat().st_size != row["bytes"]
            or hashlib.sha256(target.read_bytes()).hexdigest() != row["sha256"]
        ):
            raise ValueError("member_sha_mismatch:" + row["path"])
    receipt.update(destination=str(args.out.resolve()), all_file_hashes_verified=True)
    (args.out / "extraction_receipt.json").write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt))


if __name__ == "__main__":
    main()
