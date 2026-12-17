import hashlib
import json
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).absolute().parents[2]
OUT = ROOT / "runs/A_parent_candidates_20261209_v1"


def main():
    OUT.mkdir(exist_ok=True)
    for model in ("yolo11m", "yolo11x"):
        path = OUT / f"{model}.pt"
        if path.exists():
            raise FileExistsError(path)
        url = f"https://github.com/ultralytics/assets/releases/download/v8.3.0/{model}.pt"
        started = time.perf_counter()
        with urllib.request.urlopen(url, timeout=60) as response:
            length = response.headers.get("Content-Length")
            with path.with_suffix(".downloading").open("xb") as handle:
                while block := response.read(1024 * 1024):
                    handle.write(block)
        temporary = path.with_suffix(".downloading")
        if length:
            assert temporary.stat().st_size == int(length)
        assert temporary.stat().st_size > 10000000
        temporary.replace(path)
        with path.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
        result = dict(
            url=url,
            bytes=path.stat().st_size,
            sha256=digest,
            elapsed_s=time.perf_counter() - started,
            official_published_digest_verified=False,
            scope="computed full file SHA; load/inference verifies format separately",
        )
        (OUT / f"{model}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
