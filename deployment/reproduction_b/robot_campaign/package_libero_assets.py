import argparse
import hashlib
import io
import json
import tarfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    records = []
    archive_path = args.out / "B_official_libero_assets.tar.gz"
    with tarfile.open(archive_path, "w:gz", compresslevel=1) as archive:
        for line in args.reference.read_text("utf-8").splitlines():
            expected, relative = line.split(maxsplit=1)
            name = relative.removeprefix("./")
            path = args.assets / name
            if name == ".gitattributes" and not path.exists():
                records.append(dict(path=name, omitted_nonruntime=True, expected_md5=expected))
                continue
            data = path.read_bytes()
            normalized = False
            if hashlib.md5(data).hexdigest() != expected:
                data = data.replace(b"\r\n", b"\n")
                normalized = True
            if hashlib.md5(data).hexdigest() != expected:
                raise ValueError("original_asset_md5_mismatch:" + name)
            info = tarfile.TarInfo("assets/" + name)
            info.size = len(data)
            info.mode = 0o644
            archive.addfile(info, io.BytesIO(data))
            records.append(
                dict(
                    path="assets/" + name,
                    bytes=len(data),
                    expected_md5=expected,
                    sha256=hashlib.sha256(data).hexdigest(),
                    CRLF_to_original_LF=normalized,
                )
            )
        manifest = json.dumps(records, indent=2).encode()
        info = tarfile.TarInfo("manifest.json")
        info.size = len(manifest)
        archive.addfile(info, io.BytesIO(manifest))
    manifest_path = args.out / "manifest.json"
    manifest_path.write_bytes(manifest)
    with archive_path.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    reviewed = 0
    with tarfile.open(archive_path) as archive:
        for row in records:
            if row.get("omitted_nonruntime"):
                continue
            data = archive.extractfile(row["path"]).read()
            if (
                hashlib.sha256(data).hexdigest() != row["sha256"]
                or hashlib.md5(data).hexdigest() != row["expected_md5"]
            ):
                raise ValueError("archive_readback_mismatch")
            reviewed += 1
    receipt = dict(
        archive=str(archive_path.resolve()),
        bytes=archive_path.stat().st_size,
        sha256=digest,
        files_verified=reviewed,
        original_reference=str(args.reference),
        scope="official_runtime_asset_bytes_reconstructed_by_verified_newline_normalization",
        omissions=["nonruntime .gitattributes only"],
        all_members_readback_verified=True,
        no_upstream_files_modified=True,
    )
    (args.out / "delivery.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps(receipt))


if __name__ == "__main__":
    main()
