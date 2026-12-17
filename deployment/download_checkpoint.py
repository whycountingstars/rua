"""Resume fixed-revision model files with curl and verify their Hub hashes."""

import hashlib
import json
import subprocess
from pathlib import Path


def main():
    root = Path("/home/wangxiaoyu/rua")
    manifest = json.loads((root / "checkpoint_manifest.json").read_text())
    dest = root / "checkpoints/pi05_libero_130"
    dest.mkdir(parents=True, exist_ok=True)
    for item in manifest["files"]:
        path = dest / item["name"]
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_name(path.name + ".part")
        if not path.is_file():
            url = f"https://huggingface.co/{manifest['repo']}/resolve/{manifest['revision']}/{item['name']}"
            subprocess.run(
                [
                    "curl",
                    "-q",
                    "-fL",
                    "--retry",
                    "5",
                    "--retry-all-errors",
                    "--connect-timeout",
                    "15",
                    "--continue-at",
                    "-",
                    "--output",
                    str(partial),
                    url,
                ],
                check=True,
            )
            partial.replace(path)
        if path.stat().st_size != item["size"]:
            raise RuntimeError(f"Incorrect size: {item['name']}")
        if item.get("sha256"):
            digest = hashlib.sha256()
            with path.open("rb") as handle:
                while block := handle.read(8 * 1024 * 1024):
                    digest.update(block)
            if digest.hexdigest() != item["sha256"]:
                raise RuntimeError(f"Incorrect SHA256: {item['name']}")
        print("VERIFIED", item["name"], path.stat().st_size, flush=True)
    (root / "logs/download_complete.json").write_text(json.dumps(manifest, indent=2))
    print("RUA_SETUP_DOWNLOAD_COMPLETE", flush=True)


if __name__ == "__main__":
    main()
