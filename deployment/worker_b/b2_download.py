import fcntl
import hashlib
import json
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import range_download as ranges

ROOT = Path("/home/wangxiaoyu/rua")
DEST = ROOT / "checkpoints/B2_qwen35_4b"
CACHE = Path("/mnt/conda/wangxiaoyu/rua/cache/B2_qwen35_parts")
LOG = ROOT / "logs/B2_download_20261203"


def main():
    global LOG
    if len(sys.argv) > 2:
        LOG = Path(sys.argv[2])
    fifo = Path(sys.argv[1])
    urls = json.loads(fifo.read_text())
    fifo.unlink()
    DEST.mkdir(exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    LOG.mkdir(exist_ok=False)
    manifest = json.loads((ROOT / "worker_b2/base_metadata/manifest.json").read_text())
    with (CACHE / "download.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for route in ("us2",):
            try:
                ranges.ROUTE_ENVS.append(ranges.route_environment(route))
            except Exception:
                print("ROUTE_SETUP_FAILED", route, flush=True)
        report = dict(repo=manifest["repo"], revision=manifest["revision"], files=[])
        for item in manifest["files"]:
            target = DEST / item["name"]
            if not item["name"].endswith(".safetensors"):
                staged = ROOT / "worker_b2/base_metadata" / item["name"]
                assert ranges.valid(staged, item), "Metadata digest mismatch"
                if target.exists():
                    assert ranges.valid(target, item), "Existing metadata mismatch"
                else:
                    shutil.copyfile(staged, target)
            elif not ranges.valid(target, item):
                count = 8
                size = item["size"]
                chunk = (size + count - 1) // count
                paths = [CACHE / f"{item['name']}.part{i:02}" for i in range(count)]
                with ThreadPoolExecutor(max_workers=2) as pool:
                    futures = [
                        pool.submit(
                            ranges.part,
                            urls[item["name"]],
                            path,
                            i * chunk,
                            min((i + 1) * chunk, size) - 1,
                            size,
                        )
                        for i, path in enumerate(paths)
                    ]
                    for future in futures:
                        future.result()
                temp = target.with_suffix(target.suffix + ".assembling")
                with temp.open("wb") as dst:
                    for path in paths:
                        with path.open("rb") as src:
                            shutil.copyfileobj(src, dst, 8 * 1024 * 1024)
                assert ranges.valid(temp, item), "Full checkpoint hash mismatch"
                temp.replace(target)
            assert ranges.valid(target, item), "Final full-file digest mismatch"
            digest = hashlib.sha256()
            with target.open("rb") as src:
                while block := src.read(8 * 1024 * 1024):
                    digest.update(block)
            report["files"].append(
                dict(name=item["name"], size=target.stat().st_size, sha256=digest.hexdigest())
            )
            print("VERIFIED", item["name"], flush=True)
        report["verified_at_unix_s"] = time.time()
        (LOG / "complete.json").write_text(json.dumps(report, indent=2))
        print("B2_BASE_CHECKPOINT_COMPLETE", flush=True)


if __name__ == "__main__":
    main()
