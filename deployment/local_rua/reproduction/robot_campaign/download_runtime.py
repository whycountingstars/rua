import concurrent.futures
import hashlib
import json
import time
import urllib.request
from pathlib import Path

ROOT = Path("/home/wangxiaoyu/rua/robot_campaign_20261211")


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as handle:
        while data := handle.read(8 * 1024 * 1024):
            result.update(data)
    return result.hexdigest()


def fetch(record):
    target = ROOT / "runtime_wheels" / record["filename"]
    target.parent.mkdir(exist_ok=True)
    expected_size = record["bytes"]
    if target.exists() and target.stat().st_size == expected_size:
        if digest(target) == record["sha256"]:
            return dict(name=record["name"], verified=True, cached=True)
        raise ValueError("existing_runtime_sha_mismatch:" + target.name)
    for attempt in range(8):
        offset = target.stat().st_size if target.exists() else 0
        if offset > expected_size:
            raise ValueError("runtime_file_oversized:" + target.name)
        try:
            request = urllib.request.Request(record["url"], headers={"Range": f"bytes={offset}-"})
            with urllib.request.urlopen(request, timeout=30) as response:
                if offset and (
                    response.status != 206
                    or not response.headers.get("Content-Range", "").startswith(f"bytes {offset}-")
                ):
                    raise ValueError("invalid_runtime_resume_response")
                with target.open("ab" if offset else "wb") as handle:
                    while data := response.read(4 * 1024 * 1024):
                        if handle.tell() + len(data) > expected_size:
                            raise ValueError("runtime_response_oversized")
                        handle.write(data)
            if target.stat().st_size != expected_size or digest(target) != record["sha256"]:
                raise ValueError("runtime_integrity_failed")
            receipt = dict(**record, verified=True)
            (target.parent / (target.name + ".verified.json")).write_text(
                json.dumps(receipt, indent=2)
            )
            print(
                json.dumps(dict(name=record["name"], bytes=expected_size, verified=True)),
                flush=True,
            )
            return receipt
        except Exception as error:
            print(
                json.dumps(
                    dict(
                        name=record["name"],
                        attempt=attempt,
                        bytes=target.stat().st_size if target.exists() else 0,
                        error=repr(error),
                    )
                ),
                flush=True,
            )
            time.sleep(2)
    raise RuntimeError("runtime_download_exhausted:" + record["name"])


def main():
    manifest = json.loads((ROOT / "runtime_manifest.json").read_bytes())
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(fetch, manifest))
    (ROOT / "runtime_download_verified.json").write_text(json.dumps(results, indent=2))
    print(json.dumps(dict(verified=len(results))), flush=True)


if __name__ == "__main__":
    main()
