import hashlib
import json
import tarfile
from pathlib import Path

import requests

ROOT = Path(__file__).absolute().parents[4]
OUT = ROOT / "runs/A_robot_campaign_20261211_v1"
PACKAGES = {
    "curobo": ("NVlabs/curobo", "d64c4b0"),
    "clip": ("openai/CLIP", "a1d0717"),
    "pytorch3d": ("facebookresearch/pytorch3d", "stable"),
}


def main():
    receipt = []
    for name, (repo, revision) in PACKAGES.items():
        cached = OUT / f"{name}.receipt.json"
        if cached.exists():
            receipt.append(json.loads(cached.read_text()))
            continue
        response = requests.get(
            f"https://api.github.com/repos/{repo}/commits/{revision}", timeout=45
        )
        response.raise_for_status()
        commit = response.json()["sha"]
        response = requests.get(f"https://codeload.github.com/{repo}/tar.gz/{commit}", timeout=120)
        response.raise_for_status()
        target = OUT / f"{name}.tar.gz"
        target.write_bytes(response.content)
        receipt.append(
            dict(
                package=name,
                repository=repo,
                commit=commit,
                sha256=hashlib.sha256(response.content).hexdigest(),
                bytes=len(response.content),
            )
        )
        cached.write_text(json.dumps(receipt[-1], indent=2))
        print(json.dumps(receipt[-1]), flush=True)
    (OUT / "build_sources.json").write_text(json.dumps(receipt, indent=2))
    with tarfile.open(OUT / "campaign_sources.tar.gz", "w:gz") as bundle:
        for name in ("B_CompileOnce", "B_LOGIV"):
            path = ROOT / "external/repro_sources" / name
            if path.exists():
                bundle.add(
                    path,
                    arcname="sources/" + name,
                    filter=lambda info: None if "__pycache__" in info.name else info,
                )
        bundle.add(
            ROOT / "runs/B_repro_20261211_v1/robotwin-official-6dde571.tar.gz",
            arcname="robotwin-official-6dde571.tar.gz",
        )
        bundle.add(
            ROOT / "deployment/reproduction_b/robot_campaign/compile_once_entry.py",
            arcname="compile_once_entry.py",
        )
        for name in PACKAGES:
            bundle.add(OUT / f"{name}.tar.gz", arcname=f"{name}.tar.gz")
        bundle.add(OUT / "build_sources.json", arcname="build_sources.json")
    print("bundle_bytes", (OUT / "campaign_sources.tar.gz").stat().st_size, flush=True)


if __name__ == "__main__":
    main()
