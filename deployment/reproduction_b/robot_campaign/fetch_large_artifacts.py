import argparse
import hashlib
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def digest_file(path):
    value = hashlib.sha256()
    with path.open("rb") as handle:
        while block := handle.read(8 * 1024 * 1024):
            value.update(block)
    return value.hexdigest()


def fetch(item, directory):
    target = directory / item["filename"]
    progress = directory / (item["name"] + ".progress.json")
    events = directory / (item["name"] + ".events.jsonl")
    total = item["bytes"]
    started = time.monotonic()
    failures = 0
    try:
        if target.exists() and target.stat().st_size > total:
            raise ValueError("existing_file_larger_than_frozen_size")
        while not target.exists() or target.stat().st_size < total:
            offset = target.stat().st_size if target.exists() else 0
            end = min(offset + 32 * 1024 * 1024, total) - 1
            separator = "&" if "?" in item["url"] else "?"
            url = item["url"] + separator + f"b_range={offset}_{end}"
            request = urllib.request.Request(
                url,
                headers={
                    "Range": f"bytes={offset}-{end}",
                    "User-Agent": "rua-B-large-artifact",
                },
            )
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    actual_range = response.headers.get("Content-Range", "")
                    expected_range = f"bytes {offset}-{end}/{total}"
                    if response.status != 206 or actual_range != expected_range:
                        raise ValueError("range_response_mismatch:" + actual_range)
                    remaining = end - offset + 1
                    with target.open("ab") as handle:
                        while remaining:
                            block = response.read(min(4 * 1024 * 1024, remaining))
                            if not block:
                                raise EOFError("range_body_truncated")
                            handle.write(block)
                            remaining -= len(block)
                failures = 0
            except Exception as error:
                failures += 1
                with events.open("a", encoding="utf-8") as handle:
                    handle.write(
                        json.dumps(
                            dict(
                                offset=offset,
                                end=end,
                                error_type=type(error).__name__,
                                error=str(error),
                                consecutive_failures=failures,
                            )
                        )
                        + "\n"
                    )
                if failures >= 6:
                    raise
            row = dict(
                name=item["name"],
                bytes=target.stat().st_size if target.exists() else 0,
                expected_bytes=total,
                elapsed_seconds=time.monotonic() - started,
                verified=False,
            )
            progress.write_text(json.dumps(row, indent=2), encoding="utf-8")
        actual = digest_file(target)
        if actual != item["sha256"]:
            raise ValueError("whole_file_sha256_mismatch_preserved")
        receipt = dict(
            **item,
            path=str(target),
            verified=True,
            actual_sha256=actual,
            elapsed_seconds=time.monotonic() - started,
        )
        progress.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
        (directory / (item["name"] + ".verified.json")).write_text(
            json.dumps(receipt, indent=2), encoding="utf-8"
        )
        print(json.dumps(dict(name=item["name"], verified=True, bytes=total)), flush=True)
        return receipt
    except Exception as error:
        row = dict(
            name=item["name"],
            verified=False,
            error_type=type(error).__name__,
            error=str(error),
            bytes=target.stat().st_size if target.exists() else 0,
        )
        progress.write_text(json.dumps(row, indent=2), encoding="utf-8")
        print(json.dumps(row), flush=True)
        return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--names", nargs="+")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    items = json.loads(args.manifest.read_bytes())
    if args.names:
        items = [item for item in items if item["name"] in args.names]
    with ThreadPoolExecutor(max_workers=3) as pool:
        receipts = list(pool.map(lambda item: fetch(item, args.out), items))
    report = dict(
        all_verified=bool(receipts) and all(row["verified"] for row in receipts), artifacts=receipts
    )
    (args.out / "download_receipt.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    if not report["all_verified"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
