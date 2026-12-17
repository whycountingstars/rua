import gzip
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path("/home/wangxiaoyu/rua")


def main():
    deadline = time.monotonic() + 900
    while not (ROOT / "logs/B_performance_20261203/complete.json").exists():
        if time.monotonic() > deadline:
            raise TimeoutError("Performance batch did not finish")
        time.sleep(5)
    body = json.loads(gzip.decompress((ROOT / "worker_b/original_guard.json.gz").read_bytes()))
    result = dict(
        scope="Historical full user prompt + both RGB; no tools schema; guard probe",
        usage=None,
        model_generation_expected=False,
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    request = urllib.request.Request(
        "http://127.0.0.1:18839/v1/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    start = time.perf_counter()
    try:
        with opener.open(request, timeout=120) as response:
            payload = json.load(response)
        result.update(http_status=200, response=payload, usage=payload.get("usage"))
    except urllib.error.HTTPError as exc:
        result.update(http_status=exc.code, error=exc.read().decode())
    result["wall_s"] = time.perf_counter() - start
    (ROOT / "logs/B_20261203_r3/original_guard.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
