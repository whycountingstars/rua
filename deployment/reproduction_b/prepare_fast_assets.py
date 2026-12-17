import argparse
import hashlib
import json
import tarfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "rua-B-public-assets"})
    with urllib.request.urlopen(request, timeout=40) as response:
        return response.read()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--metadata", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--source-out", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--reuse-from", type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    args.source_out.mkdir(parents=True, exist_ok=False)
    model = json.loads(args.metadata.read_bytes())
    root = args.out / "checkpoint/files"
    root.mkdir(parents=True)
    manifest, small = [], []
    for row in model["siblings"]:
        name = row["rfilename"]
        if "/" in name or name.startswith("."):
            continue
        url = f"https://huggingface.co/{model['id']}/resolve/{model['sha']}/{name}"
        if name.endswith(".safetensors"):
            manifest.append(
                dict(
                    name="FastRUA-4B-SFT",
                    filename=name,
                    url=url,
                    bytes=row["lfs"]["size"],
                    sha256=row["lfs"]["sha256"],
                    model_id=model["id"],
                    revision=model["sha"],
                )
            )
        else:
            small.append((row, url))
    (args.out / "weight_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    def one(item):
        row, url = item
        prior = args.reuse_from / "checkpoint/files" / row["rfilename"] if args.reuse_from else None
        data = prior.read_bytes() if prior is not None and prior.is_file() else get(url)
        actual = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        actual_sha = hashlib.sha256(data).hexdigest()
        lfs = row.get("lfs")
        if lfs and (len(data) != lfs["size"] or actual_sha != lfs["sha256"]):
            raise ValueError("HF_LFS_mismatch:" + row["rfilename"])
        if not lfs and row.get("blobId") and actual != row["blobId"]:
            raise ValueError("HF_Git_blob_mismatch:" + row["rfilename"])
        (root / row["rfilename"]).write_bytes(data)
        return dict(
            name=row["rfilename"],
            bytes=len(data),
            sha256=actual_sha,
            published_lfs=lfs,
            git_blob_sha1=actual,
            published_git_blob_sha1=row.get("blobId"),
            url=url,
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        receipts = list(pool.map(one, small))
    (args.out / "small_files.json").write_text(json.dumps(receipts, indent=2), encoding="utf-8")
    url = f"https://codeload.github.com/roboterax/Fast-RUA/tar.gz/{args.commit}"
    previous_archive = (
        args.reuse_from / f"Fast-RUA_{args.commit}.tar.gz" if args.reuse_from else None
    )
    data = (
        previous_archive.read_bytes()
        if previous_archive is not None and previous_archive.is_file()
        else get(url)
    )
    archive_path = args.out / f"Fast-RUA_{args.commit}.tar.gz"
    archive_path.write_bytes(data)
    source_files = []
    not_materialized = []
    with tarfile.open(archive_path) as archive:
        for member in archive.getmembers():
            if member.isdir():
                continue
            if not member.isfile():
                not_materialized.append(
                    dict(path=member.name, type=str(member.type), linkname=member.linkname)
                )
                continue
            relative = Path(*Path(member.name).parts[1:])
            target = (args.source_out / relative).resolve()
            if not target.is_relative_to(args.source_out.resolve()):
                raise ValueError("source_archive_path_escape")
            content = archive.extractfile(member).read()
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
            source_files.append(
                dict(path=relative.as_posix(), sha256=hashlib.sha256(content).hexdigest())
            )
    source = dict(
        url=url,
        commit=args.commit,
        archive_bytes=len(data),
        archive_sha256=hashlib.sha256(data).hexdigest(),
        files=source_files,
        source_unmodified=True,
        submodule_contents_not_fetched=True,
        nonregular_members_not_materialized=not_materialized,
        full_original_archive_preserved=True,
    )
    (args.out / "source_snapshot.json").write_text(json.dumps(source, indent=2), encoding="utf-8")
    probes = []
    for item in manifest:
        request = urllib.request.Request(
            item["url"] + "?b_probe=0_1023",
            headers={"Range": "bytes=0-1023", "User-Agent": "rua-B-range"},
        )
        try:
            with urllib.request.urlopen(request, timeout=35) as response:
                raw = response.read(1024)
                probes.append(
                    dict(
                        status=response.status,
                        content_range=response.headers.get("Content-Range"),
                        received_bytes=len(raw),
                        sha256=hashlib.sha256(raw).hexdigest(),
                        verified_for_full_download=False,
                    )
                )
        except Exception as error:
            probes.append(dict(error_type=type(error).__name__, error=str(error)))
    report = dict(
        model_id=model["id"],
        revision=model["sha"],
        small_files=len(receipts),
        source_commit=args.commit,
        source_files=len(source_files),
        source_archive_bytes=len(data),
        weight_ranges=probes,
        weights_downloaded=False,
        no_GPU_model_or_robot_run=True,
    )
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
