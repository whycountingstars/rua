import argparse
import gzip
import json
import time
import urllib.error
import urllib.request
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--jobs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open("http://127.0.0.1:18839/health", timeout=10) as response:
        (args.out / "health.json").write_bytes(response.read())
    bundle = json.loads(gzip.decompress(args.jobs.read_bytes()))
    for index, job in enumerate(bundle["jobs"]):
        body = job.pop("body")
        part = body["messages"][0]["content"][1]["image_url"]
        part["url"] = bundle["images"][part["url"]]
        record = dict(index=index, **job, usage=None, selection=None)
        start = time.perf_counter()
        try:
            request = urllib.request.Request(
                "http://127.0.0.1:18839/v1/chat/completions",
                data=json.dumps(body).encode(),
                headers={"Content-Type": "application/json"},
            )
            with opener.open(request, timeout=120) as response:
                payload = json.load(response)
            record.update(
                http_status=200,
                response=payload,
                usage=payload.get("usage"),
                selection=payload["choices"][0]["message"].get("content"),
                error_category=None,
            )
        except urllib.error.HTTPError as exc:
            error = exc.read().decode()
            record.update(
                http_status=exc.code,
                error=error,
                error_category="oom"
                if "out of memory" in error.lower()
                else "guard"
                if exc.code == 400
                else "http_or_format",
            )
        except Exception as exc:
            record.update(error=f"{type(exc).__name__}: {exc}", error_category="network_or_timeout")
        record["latency_s"] = time.perf_counter() - start
        with (args.out / "predictions.jsonl").open("a") as stream:
            stream.write(json.dumps(record) + "\n")
        print(
            json.dumps(
                {
                    k: record.get(k)
                    for k in ("index", "sample_id", "temperature", "latency_s", "error_category")
                }
            ),
            flush=True,
        )
    (args.out / "complete.json").write_text(json.dumps(dict(requests=index + 1)))


if __name__ == "__main__":
    main()
