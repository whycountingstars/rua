import hashlib
import json
import time
import urllib.request
from pathlib import Path

REPO = "Haodong082399/Fast-RUA-4B-SFT"
REVISION = "80e4eac50d9a9a63e3c828af3ab6b6ec41c4d101"
ROOT = Path("/home/wangxiaoyu/rua/robot_campaign_20261211/overnight_20261212/Fast-RUA-4B-SFT")


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(
        f"https://huggingface.co/api/models/{REPO}/revision/{REVISION}?blobs=true", timeout=45
    ) as response:
        metadata = json.load(response)
    (ROOT / "source_metadata.json").write_text(json.dumps(metadata, indent=2))
    files = [
        item
        for item in metadata["siblings"]
        if item["rfilename"].endswith((".json", ".txt", ".jinja", ".safetensors"))
    ]
    files.sort(key=lambda item: item.get("size", 0))
    receipts = []
    for item in files:
        name = item["rfilename"]
        target = ROOT / name
        target.parent.mkdir(parents=True, exist_ok=True)
        expected_size = item.get("size")
        expected_sha = item.get("lfs", {}).get("sha256")
        for attempt in range(12):
            offset = target.stat().st_size if target.exists() else 0
            if offset == expected_size:
                break
            url = f"https://huggingface.co/{REPO}/resolve/{REVISION}/{name}?download=true"
            request = urllib.request.Request(url, headers={"Range": f"bytes={offset}-"})
            try:
                with urllib.request.urlopen(request, timeout=45) as response:
                    if offset and (
                        response.status != 206
                        or not response.headers.get("Content-Range", "").startswith(
                            f"bytes {offset}-"
                        )
                    ):
                        raise ValueError("range_resume_rejected")
                    with target.open("ab" if offset else "wb") as handle:
                        last = time.monotonic()
                        while chunk := response.read(4 * 1024 * 1024):
                            handle.write(chunk)
                            if time.monotonic() - last > 15:
                                handle.flush()
                                print(json.dumps(dict(file=name, bytes=handle.tell())), flush=True)
                                last = time.monotonic()
            except Exception as error:
                print(
                    json.dumps(dict(file=name, attempt=attempt, error=type(error).__name__)),
                    flush=True,
                )
                time.sleep(2)
        digest = hashlib.sha256()
        with target.open("rb") as handle:
            while chunk := handle.read(8 * 1024 * 1024):
                digest.update(chunk)
        if expected_size != target.stat().st_size or (
            expected_sha and digest.hexdigest() != expected_sha
        ):
            raise ValueError("model_file_integrity_failed:" + name)
        receipts.append(
            dict(
                name=name,
                size=expected_size,
                sha256=digest.hexdigest(),
                lfs_verified=bool(expected_sha),
            )
        )
        (ROOT / "download_receipts.json").write_text(json.dumps(receipts, indent=2))
        print(json.dumps(receipts[-1]), flush=True)
    (ROOT / "complete.json").write_text(
        json.dumps(dict(repo=REPO, revision=REVISION, files=len(receipts)))
    )


if __name__ == "__main__":
    main()
