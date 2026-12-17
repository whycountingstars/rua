import argparse
import hashlib
import json
import shutil
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path


def one_chunk(item, start, end, folder):
    final = folder / f"{start:012d}_{end:012d}.bin"
    expected_size = end - start + 1
    if final.exists() and final.stat().st_size == expected_size:
        return final
    partial = final.with_suffix(".part")
    for attempt in range(6):
        offset = partial.stat().st_size if partial.exists() else 0
        if offset > expected_size:
            raise ValueError("partial_chunk_larger_than_range")
        if offset == expected_size:
            partial.rename(final)
            return final
        first = start + offset
        separator = "&" if "?" in item["url"] else "?"
        request = urllib.request.Request(
            item["url"] + separator + f"b_parallel={first}_{end}",
            headers={"Range": f"bytes={first}-{end}", "User-Agent": "rua-B-sharded"},
        )
        try:
            with urllib.request.urlopen(request, timeout=35) as response:
                if response.status != 206 or response.headers.get("Content-Range") != (
                    f"bytes {first}-{end}/{item['bytes']}"
                ):
                    raise ValueError("content_range_mismatch")
                remaining = expected_size - offset
                with partial.open("ab") as handle:
                    while remaining:
                        block = response.read(min(4 * 1024 * 1024, remaining))
                        if not block:
                            raise EOFError("chunk_truncated")
                        handle.write(block)
                        remaining -= len(block)
            partial.rename(final)
            return final
        except Exception as error:
            with (folder / f"{start:012d}.errors.jsonl").open("a", encoding="utf-8") as handle:
                handle.write(
                    json.dumps(
                        dict(attempt=attempt, error_type=type(error).__name__, error=str(error))
                    )
                    + "\n"
                )
            if attempt == 5:
                raise
    raise RuntimeError("unreachable")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--names", nargs="+", required=True)
    parser.add_argument("--threads", type=int, default=8)
    args = parser.parse_args()
    items = [row for row in json.loads(args.manifest.read_bytes()) if row["name"] in args.names]
    block_size = 32 * 1024 * 1024
    chunks = args.out / "chunks"
    files = args.out / "files"
    chunks.mkdir(parents=True, exist_ok=True)
    files.mkdir(parents=True, exist_ok=True)
    tasks = []
    progress = {}
    started = time.monotonic()
    for item in items:
        folder = chunks / item["name"]
        folder.mkdir(exist_ok=True)
        source = files / item["filename"]
        size = source.stat().st_size if source.exists() else 0
        for start in range(0, item["bytes"], block_size):
            end = min(start + block_size, item["bytes"]) - 1
            chunk = folder / f"{start:012d}_{end:012d}.bin"
            if not chunk.exists() and end < size:
                with source.open("rb") as handle:
                    handle.seek(start)
                    chunk.write_bytes(handle.read(end - start + 1))
            tasks.append((item, start, end, folder))
        progress[item["name"]] = dict(expected_bytes=item["bytes"], verified=False)
    with ThreadPoolExecutor(max_workers=args.threads) as pool:
        future_rows = {pool.submit(one_chunk, *task): task for task in tasks}
        for future in as_completed(future_rows):
            item, start, end, _ = future_rows[future]
            result = future.result()
            row = progress[item["name"]]
            row["completed_bytes"] = row.get("completed_bytes", 0) + result.stat().st_size
            row["elapsed_seconds"] = time.monotonic() - started
            (args.out / "parallel_progress.json").write_text(
                json.dumps(progress, indent=2), encoding="utf-8"
            )
    receipts = []
    for item in items:
        target = files / item["filename"]
        merged = target.with_name(target.name + ".assembled")
        digest = hashlib.sha256()
        with merged.open("wb") as output:
            for start in range(0, item["bytes"], block_size):
                end = min(start + block_size, item["bytes"]) - 1
                chunk = chunks / item["name"] / f"{start:012d}_{end:012d}.bin"
                with chunk.open("rb") as handle:
                    while data := handle.read(4 * 1024 * 1024):
                        digest.update(data)
                        output.write(data)
        actual = digest.hexdigest()
        if merged.stat().st_size != item["bytes"] or actual != item["sha256"]:
            raise ValueError("assembled_whole_file_sha_mismatch:" + item["name"])
        if target.exists():
            preserved = target.with_name(target.name + f".serial_partial_{int(time.time())}")
            shutil.move(str(target), str(preserved))
        merged.rename(target)
        receipt = dict(
            **item,
            verified=True,
            path=str(target),
            actual_sha256=actual,
            elapsed_seconds=time.monotonic() - started,
        )
        (files / (item["name"] + ".verified.json")).write_text(
            json.dumps(receipt, indent=2), encoding="utf-8"
        )
        receipts.append(receipt)
        print(json.dumps(dict(name=item["name"], verified=True, bytes=item["bytes"])), flush=True)
    (args.out / "parallel_download_receipt.json").write_text(
        json.dumps(dict(all_verified=True, artifacts=receipts), indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
