import argparse
import hashlib
import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fetch_sharded_artifacts import one_chunk


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--download-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--names", nargs="+", required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    block_size = 32 * 1024 * 1024
    items = [item for item in json.loads(args.manifest.read_bytes()) if item["name"] in args.names]
    receipts = []
    for item in items:
        source = args.download_root / "chunks" / item["name"]
        rescue = args.out / (item["name"] + "_rescue_chunks")
        rescue.mkdir(exist_ok=True)
        paths, tasks = [], []
        for start in range(0, item["bytes"], block_size):
            end = min(start + block_size, item["bytes"]) - 1
            name = f"{start:012d}_{end:012d}.bin"
            complete = source / name
            if complete.exists() and complete.stat().st_size == end - start + 1:
                paths.append(complete)
                continue
            partial = complete.with_suffix(".part")
            local_partial = (rescue / name).with_suffix(".part")
            if partial.exists() and not local_partial.exists():
                try:
                    size = partial.stat().st_size
                    with partial.open("rb") as handle, local_partial.open("wb") as output:
                        output.write(handle.read(size))
                except FileNotFoundError:
                    if complete.is_file():
                        paths.append(complete)
                        continue
                    raise
            tasks.append((item, start, end, rescue))
            paths.append(rescue / name)
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda task: one_chunk(*task), tasks))
        target = args.out / item["filename"]
        temporary = target.with_name(target.name + ".assembling")
        digest = hashlib.sha256()
        with temporary.open("wb") as output:
            for path in paths:
                with path.open("rb") as handle:
                    while block := handle.read(8 * 1024 * 1024):
                        digest.update(block)
                        output.write(block)
        actual = digest.hexdigest()
        if temporary.stat().st_size != item["bytes"] or actual != item["sha256"]:
            raise ValueError("whole_file_hash_mismatch:" + item["name"])
        if target.exists():
            if target.stat().st_size != item["bytes"]:
                raise ValueError("existing_priority_file_has_wrong_size")
        else:
            shutil.move(str(temporary), str(target))
        receipt = dict(
            **item,
            path=str(target),
            verified=True,
            actual_sha256=actual,
            missing_chunks_rescued=len(tasks),
        )
        (args.out / (item["name"] + ".verified.json")).write_text(
            json.dumps(receipt, indent=2), encoding="utf-8"
        )
        receipts.append(receipt)
        print(json.dumps(dict(name=item["name"], verified=True, bytes=item["bytes"])), flush=True)
    (args.out / "delivery.json").write_text(
        json.dumps(dict(all_verified=True, artifacts=receipts), indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
