import concurrent.futures
import hashlib
import json
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path("/home/wangxiaoyu/rua/robot_campaign_20261211")
REVISION = "3dc3b798668feb99ac61cc9086d84cbcc3d79186"
FILES = {
    "embodiments.zip": (
        219847741,
        "85ffeff55a5066def5931224a85cfa3f8abaa1fbf779bd17789a7fb3f85bc789",
    ),
    "objects.zip": (3737778549, "6aa56b3cf1e1064f7c809308144da36b00815f8b137fef2d7e4de856f8becf27"),
    "ViT-B-32.pt": (353976522, "40d365715913c9da98579312b702a82c18be219cc2a73407c4526f58eba950af"),
}


def download(name, expected):
    size, digest = expected
    target = ROOT / "downloads" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    if name.endswith(".zip"):
        url = f"https://huggingface.co/datasets/TianxingChen/RoboTwin2.0/resolve/{REVISION}/{name}"
    else:
        url = f"https://openaipublic.azureedge.net/clip/models/{digest}/{name}"
    for attempt in range(12):
        offset = target.stat().st_size if target.exists() else 0
        if offset == size:
            break
        request = urllib.request.Request(url, headers={"Range": f"bytes={offset}-"})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                if offset and response.status != 206:
                    raise RuntimeError("resume_requires_206")
                if offset and not response.headers.get("Content-Range", "").startswith(
                    f"bytes {offset}-"
                ):
                    raise RuntimeError("resume_range_mismatch")
                with target.open("ab" if offset else "wb") as handle:
                    last = time.monotonic()
                    while block := response.read(4 * 1024 * 1024):
                        handle.write(block)
                        if time.monotonic() - last > 20:
                            handle.flush()
                            print(
                                json.dumps(dict(file=name, bytes=handle.tell(), expected=size)),
                                flush=True,
                            )
                            last = time.monotonic()
        except Exception as error:
            print(
                json.dumps(dict(file=name, attempt=attempt, error=type(error).__name__)), flush=True
            )
            time.sleep(3)
    actual = hashlib.sha256()
    with target.open("rb") as handle:
        while block := handle.read(8 * 1024 * 1024):
            actual.update(block)
    if target.stat().st_size != size or actual.hexdigest() != digest:
        raise RuntimeError(f"asset_integrity_failed:{name}")
    if name.endswith(".zip"):
        assets = ROOT / "assets"
        assets.mkdir(exist_ok=True)
        with zipfile.ZipFile(target) as archive:
            for entry in archive.infolist():
                if not (assets / entry.filename).resolve().is_relative_to(assets.resolve()):
                    raise ValueError("zip_path_escape")
                if (entry.external_attr >> 16) & 0o170000 == 0o120000:
                    raise ValueError("zip_symlink")
            archive.extractall(assets)
    receipt = dict(file=name, sha256=digest, bytes=size, revision=REVISION, verified=True)
    (ROOT / "downloads" / (name + ".verified.json")).write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt), flush=True)
    return receipt


if __name__ == "__main__":
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        result = list(pool.map(lambda item: download(*item), FILES.items()))
    (ROOT / "assets_verified.json").write_text(json.dumps(result, indent=2))
