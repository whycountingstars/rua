import argparse
import concurrent.futures
import hashlib
import json
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

URLS = {
    "logiv_repository": "https://api.github.com/repos/Enqiao-Lu/LOGIV",
    "logiv_project": "https://enqiao-lu.github.io/logiv-project/",
    "compile_repository": "https://api.github.com/repos/Orillusion/embodied-skill-rsi",
    "fast_rua_repository": "https://api.github.com/repos/roboterax/Fast-RUA",
    "fast_rua_project": "https://roboterax.github.io/Fast-RUA",
    "forkcast_arxiv": "https://arxiv.org/abs/2610.18650",
    "compile_arxiv": "https://arxiv.org/abs/2610.25114",
    "logiv_arxiv": "https://arxiv.org/abs/2610.40016",
    "scar_arxiv": "https://arxiv.org/abs/2612.01225",
    "fast_rua_arxiv": "https://arxiv.org/abs/2612.06021",
}


def fetch(name, url, out):
    request = urllib.request.Request(url, headers={"User-Agent": "RUA-reproduction-audit/1.0"})
    result = dict(
        name=name,
        requested_url=url,
        checked_shanghai=datetime.now(timezone(timedelta(hours=8))).isoformat(),
    )
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            raw = response.read(8_000_000)
            result.update(status=response.status, final_url=response.url)
            result["headers"] = {
                k: v
                for k, v in response.headers.items()
                if k.lower() in {"content-type", "content-length", "etag", "last-modified"}
            }
    except urllib.error.HTTPError as error:
        raw = error.read(1_000_000)
        result.update(status=error.code, error_type=type(error).__name__, error=str(error))
    except Exception as error:
        raw = b""
        result.update(status=None, error_type=type(error).__name__, error=str(error))
    (out / f"{name}.body").write_bytes(raw)
    result.update(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--urls", type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    urls = json.loads(args.urls.read_bytes()) if args.urls else URLS
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(fetch, name, url, args.out) for name, url in urls.items()]
        results = [f.result() for f in futures]
    (args.out / "receipts.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(results, ensure_ascii=False))


if __name__ == "__main__":
    main()
