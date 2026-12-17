"""Fixed-revision range downloader; eight bounded streams, then full SHA256."""

import fcntl
import hashlib
import json
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path("/home/wangxiaoyu/rua")
CACHE = Path("/mnt/conda/wangxiaoyu/rua/cache/checkpoint_parts")


def download_part(url, path, start, end):
    total = end - start + 1
    for attempt in range(6):
        have = path.stat().st_size if path.exists() else 0
        if have == total:
            return
        if have > total:
            raise RuntimeError("Oversized cached checkpoint part")
        try:
            body = path.with_suffix(".transfer")
            headers = path.with_suffix(".headers")
            process = subprocess.run(
                [
                    "curl",
                    "-q",
                    "-fsSL",
                    "--connect-timeout",
                    "15",
                    "--max-time",
                    "900",
                    "--speed-limit",
                    "10000",
                    "--speed-time",
                    "60",
                    "--range",
                    f"{start + have}-{end}",
                    "--dump-header",
                    str(headers),
                    "--output",
                    str(body),
                    url,
                ],
                capture_output=True,
            )
            expected = f"content-range: bytes {start + have}-"
            valid = headers.exists() and expected in headers.read_text().lower()
            if valid and body.exists() and body.stat().st_size <= total - have:
                with path.open("ab") as output, body.open("rb") as source:
                    while block := source.read(4 * 1024 * 1024):
                        output.write(block)
            elif process.returncode == 0:
                raise RuntimeError("Server did not honor requested byte range")
            if path.stat().st_size == total:
                print("PART_VERIFIED_SIZE", path.name, total, flush=True)
                return
        except OSError as exc:
            print("PART_RETRY", path.name, attempt + 1, type(exc).__name__, flush=True)
            time.sleep(min(2**attempt, 15))
    raise RuntimeError(f"Checkpoint range download failed: {path.name}")


def main():
    manifest = json.loads((ROOT / "checkpoint_manifest.json").read_text())
    item = next(x for x in manifest["files"] if x["name"] == "model.safetensors")
    dest = ROOT / "checkpoints/pi05_libero_130"
    target = dest / item["name"]
    if not target.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        url = f"https://huggingface.co/{manifest['repo']}/resolve/{manifest['revision']}/{item['name']}"
        count = 8
        size = (item["size"] + count - 1) // count
        parts = [CACHE / f"part{i:02d}" for i in range(count)]
        previous = target.with_name(target.name + ".part")
        if previous.exists() and not parts[0].exists() and previous.stat().st_size <= size:
            import shutil

            shutil.copyfile(previous, parts[0])
        with ThreadPoolExecutor(max_workers=count) as executor:
            futures = [
                executor.submit(
                    download_part, url, path, i * size, min((i + 1) * size, item["size"]) - 1
                )
                for i, path in enumerate(parts)
            ]
            for future in futures:
                future.result()
        assembled = dest / "model.safetensors.assembling"
        digest = hashlib.sha256()
        with assembled.open("wb") as output:
            for path in parts:
                with path.open("rb") as handle:
                    while block := handle.read(8 * 1024 * 1024):
                        digest.update(block)
                        output.write(block)
        if assembled.stat().st_size != item["size"] or digest.hexdigest() != item["sha256"]:
            raise RuntimeError("Checkpoint integrity verification failed")
        assembled.replace(target)
        print("MODEL_SHA256_VERIFIED", digest.hexdigest(), flush=True)
    # Verify every file with the common final validator.
    from download_checkpoint import main as verify

    verify()


if __name__ == "__main__":
    CACHE.mkdir(parents=True, exist_ok=True)
    with (CACHE / "download.lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("Another task downloader owns these checkpoint parts") from None
        main()
