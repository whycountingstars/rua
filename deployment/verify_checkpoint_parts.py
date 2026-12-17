"""Compare short byte samples with the fixed remote source, without model loading."""

import hashlib
import json
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path("/home/wangxiaoyu/rua")
CACHE = Path("/mnt/conda/wangxiaoyu/rua/cache/checkpoint_parts")


def check(item_id):
    i, fraction = item_id
    manifest = json.loads((ROOT / "checkpoint_manifest.json").read_text())
    item = next(x for x in manifest["files"] if x["name"] == "model.safetensors")
    size = item["size"] // 8
    path = CACHE / f"part{i:02d}"
    relative = int((size - 65536) * fraction)
    offset = i * size + relative
    url = (
        f"https://huggingface.co/{manifest['repo']}/resolve/{manifest['revision']}/"
        f"{item['name']}?download=true&probe={i}_{relative}"
    )
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        dest = Path(tmp) / "sample"
        process = subprocess.run(
            [
                "curl",
                "-q",
                "-fsSL",
                "--connect-timeout",
                "10",
                "--max-time",
                "45",
                "--range",
                f"{offset}-{offset + 65535}",
                "--output",
                str(dest),
                url,
            ],
            capture_output=True,
        )
        if process.returncode:
            return {"part": i, "offset": relative, "probe": "network_failed"}
        data = dest.read_bytes()
    with path.open("rb") as f:
        f.seek(relative)
        local = f.read(65536)
    return {
        "part": i,
        "offset": relative,
        "sample_match": data == local,
        "source_size": len(data),
        "sha_local": hashlib.sha256(local).hexdigest(),
        "sha_source": hashlib.sha256(data).hexdigest(),
    }


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=8) as pool:
        cases = [(i, fraction) for i in range(8) for fraction in (0.125, 0.25, 0.5, 0.75, 1)]
        results = list(pool.map(check, cases))
    (ROOT / "logs/part_sample_check.json").write_text(json.dumps(results, indent=2))
    print(json.dumps([r for r in results if r.get("sample_match") is not True], indent=2))
    print("MATCHED", sum(r.get("sample_match") is True for r in results), "OF", len(results))
