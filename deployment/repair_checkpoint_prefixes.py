"""Re-download the old prefixes, preserving each curl response's exact byte range."""

import hashlib
import json
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path("/home/wangxiaoyu/rua")
CACHE = Path("/mnt/conda/wangxiaoyu/rua/cache/checkpoint_parts")
MANIFEST = json.loads((ROOT / "checkpoint_manifest.json").read_text())
ITEM = next(x for x in MANIFEST["files"] if x["name"] == "model.safetensors")
SIZE = ITEM["size"] // 8


def repair(i):
    path = CACHE / f"part{i:02d}"
    tail = path.with_suffix(".transfer")
    headers = path.with_suffix(".headers").read_text().lower()
    start, end, total = map(int, re.findall(r"content-range: bytes (\d+)-(\d+)/(\d+)", headers)[-1])
    prefix_size = start - i * SIZE
    assert total == ITEM["size"] and end == (i + 1) * SIZE - 1
    assert tail.stat().st_size == SIZE - prefix_size
    prefix = CACHE / f"clean_prefix{i:02d}"
    url = (
        f"https://huggingface.co/{MANIFEST['repo']}/resolve/{MANIFEST['revision']}/"
        f"{ITEM['name']}?download=true&repair_prefix={i}"
    )
    if not prefix.exists() or prefix.stat().st_size != prefix_size:
        for attempt in range(5):
            response_headers = CACHE / f"clean_prefix{i:02d}.headers"
            result = subprocess.run(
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
                    f"{i * SIZE}-{start - 1}",
                    "--dump-header",
                    str(response_headers),
                    "--output",
                    str(prefix),
                    url,
                ],
                capture_output=True,
            )
            valid = (
                f"content-range: bytes {i * SIZE}-{start - 1}/"
                in response_headers.read_text().lower()
            )
            if result.returncode == 0 and valid and prefix.stat().st_size == prefix_size:
                break
            print("PREFIX_RETRY", i, attempt + 1, flush=True)
            time.sleep(2)
        else:
            raise RuntimeError(f"Unable to fetch a clean prefix for part {i}")
    repaired = CACHE / f"clean_part{i:02d}"
    with repaired.open("wb") as output:
        for source in (prefix, tail):
            with source.open("rb") as handle:
                while block := handle.read(8 * 1024 * 1024):
                    output.write(block)
    assert repaired.stat().st_size == SIZE
    print("CLEAN_PART_READY", i, flush=True)
    return repaired


def main():
    with ThreadPoolExecutor(max_workers=8) as pool:
        parts = list(pool.map(repair, range(8)))
    dest = ROOT / "checkpoints/pi05_libero_130/model.safetensors.assembling"
    digest = hashlib.sha256()
    with dest.open("wb") as output:
        for path in parts:
            with path.open("rb") as source:
                while block := source.read(8 * 1024 * 1024):
                    digest.update(block)
                    output.write(block)
    print("REPAIRED_SHA256", digest.hexdigest(), flush=True)
    if digest.hexdigest() != ITEM["sha256"]:
        raise RuntimeError("Repaired checkpoint still fails its full SHA256")
    dest.replace(dest.with_name("model.safetensors"))
    from download_checkpoint import main as validate

    validate()


if __name__ == "__main__":
    main()
