import argparse
import hashlib
import json
import os
import urllib.request
from pathlib import Path

ROOT = Path("/home/wangxiaoyu/rua")
OUT = ROOT / "logs/B2_metadata_20261203"


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "rua-worker-b-comparison"})
    with urllib.request.urlopen(request, timeout=45) as response:
        return response.read()


def main():
    global OUT
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out:
        OUT = args.out
    OUT.mkdir(exist_ok=False)
    repo = "Qwen/Qwen3.5-4B"
    info = json.loads(fetch(f"https://huggingface.co/api/models/{repo}?blobs=true"))
    revision = info["sha"]
    selected = []
    for item in info["siblings"]:
        name = item["rfilename"]
        if "/" in name or not name.endswith((".json", ".jinja", ".txt", ".safetensors")):
            continue
        selected.append(
            dict(
                name=name,
                size=item.get("size"),
                sha256=(item.get("lfs") or {}).get("sha256"),
                git_sha1=item.get("blobId"),
            )
        )
    result = dict(
        repo=repo, revision=revision, files=selected, credentials_used=False, gpu_used=False
    )
    (OUT / "manifest.json").write_text(json.dumps(result, indent=2))
    for item in selected:
        if item["name"].endswith(".safetensors") or (item["size"] or 0) > 32_000_000:
            continue
        raw = fetch(f"https://huggingface.co/{repo}/resolve/{revision}/{item['name']}")
        (OUT / item["name"]).write_bytes(raw)
        if item["sha256"]:
            assert hashlib.sha256(raw).hexdigest() == item["sha256"]
        elif item["git_sha1"]:
            assert hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() == item["git_sha1"]
    (OUT / "complete.json").write_text(json.dumps(dict(status="complete", **result)))
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    main()
