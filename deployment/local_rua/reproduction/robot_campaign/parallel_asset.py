import concurrent.futures
import hashlib
import json
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path("/home/wangxiaoyu/rua/robot_campaign_20261211")
NAME = "objects.zip"
SIZE = 3737778549
EXPECTED = "6aa56b3cf1e1064f7c809308144da36b00815f8b137fef2d7e4de856f8becf27"
URL = "https://huggingface.co/datasets/TianxingChen/RoboTwin2.0/resolve/3dc3b798668feb99ac61cc9086d84cbcc3d79186/objects.zip"
BLOCK = 8 * 1024 * 1024
CANCEL = threading.Event()


def chunk(index):
    start, end = index * BLOCK, min(SIZE, (index + 1) * BLOCK) - 1
    target = ROOT / "downloads/object_parts" / f"{index:04d}.part"
    if target.exists() and target.stat().st_size == end - start + 1:
        return index
    for attempt in range(4):
        if CANCEL.is_set():
            raise RuntimeError('asset_download_cancelled_after_peer_failure')
        try:
            request = urllib.request.Request(
                URL, headers={"Range": f"bytes={start}-{end}"}
            )
            with urllib.request.urlopen(request, timeout=40) as response:
                expected_range = f"bytes {start}-{end}/{SIZE}"
                if (
                    response.status != 206
                    or response.headers.get("Content-Range") != expected_range
                ):
                    raise ValueError("asset_range_mismatch")
                content = response.read(end - start + 2)
                if len(content) != end - start + 1:
                    raise ValueError("asset_range_short_read")
            target.write_bytes(content)
            print(json.dumps(dict(chunk=index, bytes=len(content), completed=True)), flush=True)
            return index
        except Exception as error:
            print(
                json.dumps(dict(chunk=index, attempt=attempt, error=type(error).__name__)),
                flush=True,
            )
            time.sleep(2)
    CANCEL.set()
    raise RuntimeError("asset_chunk_exhausted:" + str(index))


def main():
    parts = ROOT / "downloads/object_parts"
    parts.mkdir(exist_ok=True)
    old = ROOT / "downloads" / NAME
    if old.exists():
        with old.open("rb") as source:
            index = 0
            while len(content := source.read(BLOCK)) == BLOCK:
                target = parts / f"{index:04d}.part"
                if not target.exists():
                    target.write_bytes(content)
                index += 1
    count = (SIZE + BLOCK - 1) // BLOCK
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        futures = [pool.submit(chunk, index) for index in range(count)]
        try:
            for future in concurrent.futures.as_completed(futures):
                future.result()
        except BaseException:
            CANCEL.set()
            for future in futures:
                future.cancel()
            raise
    target = ROOT / "downloads/objects.parallel.zip"
    digest = hashlib.sha256()
    with target.open("wb") as output:
        for index in range(count):
            data = (parts / f"{index:04d}.part").read_bytes()
            digest.update(data)
            output.write(data)
    if digest.hexdigest() != EXPECTED:
        raise ValueError("assembled_asset_sha_mismatch")
    import zipfile

    with zipfile.ZipFile(target) as archive:
        assets = ROOT / "assets"
        for name in archive.namelist():
            if not (assets / name).resolve().is_relative_to(assets.resolve()):
                raise ValueError("asset_zip_path_escape")
        archive.extractall(assets)
    receipt = dict(file=NAME, bytes=SIZE, sha256=EXPECTED, verified=True, parallel=True)
    (ROOT / "downloads/objects.zip.verified.json").write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt), flush=True)


if __name__ == "__main__":
    main()
