import hashlib
import json
import tarfile
from pathlib import Path

import requests

ROOT = Path(__file__).absolute().parents[4]
OUT = ROOT / "runs/A_robot_campaign_20261211_v1/clip_dependencies"


def main():
    OUT.mkdir(exist_ok=True)
    records = []
    for name, version in [("ftfy", "6.3.1"), ("regex", "2024.11.6")]:
        response = requests.get(f"https://pypi.org/pypi/{name}/{version}/json", timeout=40)
        response.raise_for_status()
        candidates = [
            row
            for row in response.json()["urls"]
            if row["filename"].endswith(".whl")
            and (
                row["filename"].endswith("py3-none-any.whl")
                or ("cp310-cp310-manylinux" in row["filename"] and "x86_64" in row["filename"])
            )
        ]
        selected = sorted(candidates, key=lambda row: row["filename"])[0]
        target = OUT / selected["filename"]
        if not target.is_file():
            response = requests.get(selected["url"], timeout=90)
            response.raise_for_status()
            target.write_bytes(response.content)
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        if digest != selected["digests"]["sha256"] or target.stat().st_size != selected["size"]:
            raise ValueError("clip_dependency_integrity")
        records.append(
            dict(
                name=name,
                version=version,
                filename=target.name,
                sha256=digest,
                bytes=target.stat().st_size,
                url=selected["url"],
            )
        )
    (OUT / "manifest.json").write_text(json.dumps(records, indent=2))
    archive = OUT.parent / "clip_dependencies.tar"
    with tarfile.open(archive, "w") as handle:
        handle.add(OUT / "manifest.json", arcname="manifest.json")
        for row in records:
            handle.add(OUT / row["filename"], arcname=row["filename"])
    receipt = dict(
        path=str(archive),
        bytes=archive.stat().st_size,
        sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
        files=records,
    )
    (OUT.parent / "clip_dependencies_archive.json").write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt), flush=True)


if __name__ == "__main__":
    main()
