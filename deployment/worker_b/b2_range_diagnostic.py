import json
import re
import subprocess
import sys
from pathlib import Path

import range_download as ranges

ROOT = Path("/home/wangxiaoyu/rua")
CACHE = Path("/mnt/conda/wangxiaoyu/rua/cache/B2_qwen35_parts")


def main():
    urls = json.load(sys.stdin)
    manifest = json.loads((ROOT / "worker_b2/base_metadata/manifest.json").read_text())
    out = []
    for item in manifest["files"]:
        if not item["name"].endswith(".safetensors"):
            continue
        size = item["size"]
        chunk = (size + 7) // 8
        for index in range(8):
            path = CACHE / f"{item['name']}.part{index:02}"
            expected = min(chunk, size - index * chunk)
            have = path.stat().st_size if path.exists() else 0
            if have >= expected:
                continue
            start = index * chunk + have
            entry = dict(file=item["name"], part=index, have=have, expected=expected)
            for route in ["us1", "us2", "us3"]:
                headers = Path("/mnt/conda/wangxiaoyu/rua/tmp/B2_probe_" + route + ".headers")
                env = ranges.route_environment(route)
                result = subprocess.run(
                    [
                        "curl",
                        "-q",
                        "-sSL",
                        "--connect-timeout",
                        "8",
                        "--max-time",
                        "25",
                        "--range",
                        f"{start}-{min(start + 1023, size - 1)}",
                        "--dump-header",
                        str(headers),
                        "-o",
                        "/dev/null",
                        "-w",
                        "http=%{http_code} bytes=%{size_download} seconds=%{time_total}",
                        urls[item["name"]],
                    ],
                    capture_output=True,
                    text=True,
                    env=env,
                )
                clean = re.sub(r"https?://\S+", "[URL]", result.stderr)
                raw = headers.read_text() if headers.exists() else ""
                wanted = [
                    line
                    for line in raw.splitlines()
                    if line.lower().startswith(("http/", "content-range:", "content-length:"))
                ]
                entry[route] = dict(
                    code=result.returncode, status=result.stdout, error=clean[:200], headers=wanted
                )
            out.append(entry)
            print(json.dumps(entry), flush=True)
    print("DIAGNOSTIC_COMPLETE", len(out), flush=True)


if __name__ == "__main__":
    main()
