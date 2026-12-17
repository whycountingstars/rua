"""Pinned multi-file checkpoint download with exclusive ownership and full hashes."""

import argparse
import fcntl
import hashlib
import json
import os
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path("/home/wangxiaoyu/rua")
DEST = ROOT / "checkpoints/coder4b"
CACHE = Path("/mnt/conda/wangxiaoyu/rua/cache/coder4b_parts_v2")
ROUTE_ENVS = []


def route_environment(route):
    script = (
        '. /usr/local/bin/SCI_NET use "$1" >/dev/null; '
        "python3 -c 'import os,json; print(json.dumps({k:v for k,v in os.environ.items() "
        'if k.lower().endswith("_proxy")}))\''
    )
    proxies = json.loads(subprocess.check_output(["bash", "-c", script, "bash", route], text=True))
    return {**os.environ, **proxies}


def recover_transfer(path, start, end, size):
    have = path.stat().st_size if path.exists() else 0
    body, headers = Path(str(path) + ".transfer"), Path(str(path) + ".headers")
    if not body.exists() or not headers.exists():
        return
    ranges = re.findall(r"content-range:\s*bytes\s+(\d+)-(\d+)/(\d+)", headers.read_text().lower())
    if (
        ranges
        and int(ranges[-1][0]) == start + have
        and int(ranges[-1][1]) <= end
        and int(ranges[-1][2]) == size
        and body.stat().st_size <= int(ranges[-1][1]) - int(ranges[-1][0]) + 1
        and body.stat().st_size <= end - start + 1 - have
    ):
        with path.open("ab") as dst, body.open("rb") as src:
            while block := src.read(8 * 1024 * 1024):
                dst.write(block)
        print("RECOVERED_TRANSFER", path.name, path.stat().st_size, flush=True)


def digest(path, algorithm):
    h = hashlib.new(algorithm)
    if algorithm == "sha1":
        h.update(f"blob {path.stat().st_size}\0".encode())
    with path.open("rb") as src:
        while block := src.read(8 * 1024 * 1024):
            h.update(block)
    return h.hexdigest()


def valid(path, item):
    if not path.exists() or path.stat().st_size != item["size"]:
        return False
    return digest(path, "sha256" if item["sha256"] else "sha1") == (
        item["sha256"] or item["git_sha1"]
    )


def part(url, path, start, end, size):
    total = end - start + 1
    recover_transfer(path, start, end, size)
    failures = 0
    attempt = 0
    while failures < 16:
        have = path.stat().st_size if path.exists() else 0
        if have == total:
            return
        if have > total:
            raise RuntimeError("Oversized part: " + path.name)
        body, headers = Path(str(path) + ".transfer"), Path(str(path) + ".headers")
        request_end = min(end, start + have + 64 * 1024 * 1024 - 1)
        body.unlink(missing_ok=True)
        headers.unlink(missing_ok=True)
        result = subprocess.run(
            [
                "curl",
                "-q",
                "-fsSL",
                "--connect-timeout",
                "8",
                "--max-time",
                "60",
                "--speed-limit",
                "10000",
                "--speed-time",
                "45",
                "--range",
                f"{start + have}-{request_end}",
                "--dump-header",
                str(headers),
                "--output",
                str(body),
                url,
            ],
            capture_output=True,
            env=ROUTE_ENVS[(int(path.name[-2:]) + attempt) % len(ROUTE_ENVS)]
            if ROUTE_ENVS
            else None,
        )
        ranges = re.findall(
            r"content-range:\s*bytes\s+(\d+)-(\d+)/(\d+)",
            headers.read_text().lower() if headers.exists() else "",
        )
        correct = ranges and tuple(map(int, ranges[-1])) == (start + have, request_end, size)
        advanced = (
            correct and body.exists() and 0 < body.stat().st_size <= request_end - start - have + 1
        )
        if advanced:
            with path.open("ab") as dst, body.open("rb") as src:
                while block := src.read(8 * 1024 * 1024):
                    dst.write(block)
            print("PROGRESS", path.name, path.stat().st_size, "/", total, flush=True)
            failures = 0
        elif result.returncode == 0:
            raise RuntimeError("Invalid Content-Range: " + path.name)
        if path.exists() and path.stat().st_size == total:
            return
        attempt += 1
        if not advanced:
            failures += 1
            time.sleep(min(2**failures, 8))
    raise RuntimeError("Range failed: " + path.name)


def main(urls=None):
    ROUTE_ENVS.extend(route_environment(route) for route in ("us1", "us2", "us3"))
    manifest = json.loads((ROOT / "manifest.json").read_text())
    DEST.mkdir(parents=True, exist_ok=True)
    report = {"repo": manifest["repo"], "revision": manifest["revision"], "files": []}
    for item in sorted(manifest["files"], key=lambda x: x["size"]):
        target = DEST / item["name"]
        staged = ROOT / "coder_metadata" / item["name"]
        if not valid(target, item) and valid(staged, item):
            import shutil

            shutil.copyfile(staged, target)
        if not valid(target, item):
            url = f"https://huggingface.co/{manifest['repo']}/resolve/{manifest['revision']}/{item['name']}"
            url = (urls or {}).get(item["name"], url)
            if item["size"] < 32_000_000:
                temp = target.with_suffix(target.suffix + ".assembling")
                subprocess.run(
                    [
                        "curl",
                        "-q",
                        "-fsSL",
                        "--retry",
                        "5",
                        "--connect-timeout",
                        "20",
                        "--max-time",
                        "180",
                        "--output",
                        str(temp),
                        url,
                    ],
                    check=True,
                )
                if not valid(temp, item):
                    raise RuntimeError("Small-file hash mismatch: " + item["name"])
                temp.replace(target)
                print("VERIFIED", item["name"], flush=True)
                report["files"].append(
                    {"name": item["name"], "size": item["size"], "sha256": digest(target, "sha256")}
                )
                continue
            count = 1 if item["size"] < 512_000_000 else 8
            chunk = (item["size"] + count - 1) // count
            paths = [CACHE / f"{item['name']}.part{i:02}" for i in range(count)]
            with ThreadPoolExecutor(max_workers=count) as executor:
                futures = [
                    executor.submit(
                        part,
                        url,
                        p,
                        i * chunk,
                        min((i + 1) * chunk, item["size"]) - 1,
                        item["size"],
                    )
                    for i, p in enumerate(paths)
                ]
                for future in futures:
                    future.result()
            temp = target.with_suffix(target.suffix + ".assembling")
            with temp.open("wb") as dst:
                for path in paths:
                    with path.open("rb") as src:
                        while block := src.read(8 * 1024 * 1024):
                            dst.write(block)
            if not valid(temp, item):
                raise RuntimeError(
                    "Full-file hash mismatch; preserve parts for investigation: " + item["name"]
                )
            temp.replace(target)
        report["files"].append(
            {
                "name": item["name"],
                "size": target.stat().st_size,
                "sha256": digest(target, "sha256"),
            }
        )
        print("VERIFIED", item["name"], flush=True)
    index = json.loads((DEST / "model.safetensors.index.json").read_text())
    assert all((DEST / name).is_file() for name in set(index["weight_map"].values()))
    (ROOT / "logs/coder_download_complete.json").write_text(json.dumps(report, indent=2))
    print("CODER_CHECKPOINT_COMPLETE", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--urls-fifo", type=Path)
    args = parser.parse_args()
    CACHE.mkdir(parents=True, exist_ok=True)
    with (CACHE.parent / "coder4b_download.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        urls = None
        if args.urls_fifo:
            import stat

            assert stat.S_ISFIFO(args.urls_fifo.stat().st_mode)
            urls = json.loads(args.urls_fifo.read_text())
            args.urls_fifo.unlink()
        main(urls)
