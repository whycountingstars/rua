"""Workstation fallback for small public model files; keep large weights remote."""

import json
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection  # noqa: E402


def main():
    manifest = json.loads((Path(__file__).parent / "manifest.json").read_text())
    files = [x for x in manifest["files"] if x["size"] < 32_000_000]

    def fetch(item):
        dest = Path(__file__).parent / item["name"]
        if dest.exists() and dest.stat().st_size == item["size"]:
            return dest
        url = f"https://huggingface.co/{manifest['repo']}/resolve/{manifest['revision']}/{item['name']}"
        with urllib.request.urlopen(url, timeout=60) as response:
            data = response.read()
        if len(data) != item["size"]:
            raise RuntimeError("Size mismatch: " + item["name"])
        dest.write_bytes(data)
        return dest

    with ThreadPoolExecutor(max_workers=4) as pool:
        paths = list(pool.map(fetch, files))
    with node_connection() as node, node.open_sftp() as sftp:
        for path in paths:
            # A separate staging directory avoids racing the active remote writer.
            try:
                sftp.mkdir("/home/wangxiaoyu/rua/coder_metadata")
            except OSError:
                pass
            sftp.put(str(path), "/home/wangxiaoyu/rua/coder_metadata/" + path.name)
    print("STAGED_SMALL_FILES", len(paths))


if __name__ == "__main__":
    main()
