import argparse
import hashlib
import json
import tarfile
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from email import message_from_bytes
from pathlib import Path


def inspect_wheel(path, root, metadata_directory):
    with zipfile.ZipFile(path) as handle:
        names = [name for name in handle.namelist() if name.endswith(".dist-info/METADATA")]
        if len(names) != 1:
            raise ValueError("wheel_metadata_ambiguous:" + path.name)
        metadata = message_from_bytes(handle.read(names[0]))
    name, version = metadata["Name"], metadata["Version"]
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    url = f"https://pypi.org/pypi/{name}/{version}/json"
    request = urllib.request.Request(url, headers={"User-Agent": "rua-B-offline-verification"})
    with urllib.request.urlopen(request, timeout=20) as response:
        raw = response.read()
    destination = metadata_directory / (name + "-" + version + ".json")
    destination.write_bytes(raw)
    record = next(row for row in json.loads(raw)["urls"] if row["filename"] == path.name)
    return dict(
        path=str(path.relative_to(root)),
        name=name,
        version=version,
        bytes=path.stat().st_size,
        sha256=digest,
        publisher_sha256=record["digests"]["sha256"],
        sha256_matches=digest == record["digests"]["sha256"],
        url=record["url"],
        requires_dist=metadata.get_all("Requires-Dist", []),
        binary_platform_unexecuted=True,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    args.root = args.root.resolve()
    args.out.mkdir(parents=True, exist_ok=False)
    metadata_directory = args.out / "pypi_metadata"
    metadata_directory.mkdir()
    folders = [
        args.root / "sim_wheelhouse_cp310_linux",
        args.root / "curobo_wheelhouse_cp310_linux",
        args.root / "logiv_dependencies/wheelhouse_cp310_linux",
    ]
    files = sorted(path for folder in folders for path in folder.glob("*.whl"))
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [
            pool.submit(inspect_wheel, path, args.root, metadata_directory) for path in files
        ]
        rows = []
        for future, path in zip(futures, files, strict=True):
            try:
                rows.append(future.result())
            except Exception as error:
                rows.append(
                    dict(
                        path=str(path.relative_to(args.root)),
                        sha256_matches=False,
                        error_type=type(error).__name__,
                        error=str(error),
                    )
                )
    report = dict(
        scope="offline_cp310_Linux_amd64_artifacts_not_runtime_success",
        all_publisher_hashes_match=bool(rows) and all(row["sha256_matches"] for row in rows),
        wheel_count=len(rows),
        wheels=rows,
        torch_downloaded=any(row.get("name", "").lower() == "torch" for row in rows),
        limits=[
            "native_wheels_not_executed_on_Windows",
            "toppra_sdist_requires_Linux_build",
            "cuRobo_native_extension_requires_A_CUDA_build",
            "dependency_closure_not_assumed",
        ],
    )
    (args.out / "inventory.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if args.archive is not None and report["all_publisher_hashes_match"]:
        with tarfile.open(args.archive, "w") as handle:
            for path in files:
                handle.add(path, arcname=str(path.relative_to(args.root)), recursive=False)
            for path in sorted((args.root / "logiv_dependencies").glob("*.tar.gz")):
                handle.add(path, arcname=str(path.relative_to(args.root)), recursive=False)
            for name in ("dependencies.json", "sdist_receipts.json"):
                path = args.root / "logiv_dependencies" / name
                handle.add(path, arcname=str(path.relative_to(args.root)), recursive=False)
            for path in sorted(Path(__file__).parent.glob("*.py")):
                handle.add(path, arcname="B_bridge/" + path.name, recursive=False)
            handle.add(args.out / "inventory.json", arcname="inventory.json", recursive=False)
        receipt = dict(
            file=str(args.archive),
            bytes=args.archive.stat().st_size,
            sha256=hashlib.sha256(args.archive.read_bytes()).hexdigest(),
        )
        args.archive.with_suffix(".sha256.json").write_text(
            json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(receipt))
    print(
        json.dumps(
            {
                key: report[key]
                for key in ("all_publisher_hashes_match", "wheel_count", "torch_downloaded")
            }
        )
    )
    if not report["all_publisher_hashes_match"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
