import argparse
import hashlib
import json
import urllib.request
import zipfile
from email import message_from_bytes
from pathlib import Path


def get(url):
    with urllib.request.urlopen(
        urllib.request.Request(url, headers={"User-Agent": "rua-B-fast-runtime"}), timeout=30
    ) as response:
        return response.read()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    metadata = get("https://pypi.org/pypi/rlinf-robotwin-runtime/0.1.1/json")
    (args.out / "pypi.json").write_bytes(metadata)
    data = json.loads(metadata)
    artifacts = [row for row in data["urls"] if row["filename"].endswith(".whl")]
    reports = []
    for row in artifacts:
        raw = get(row["url"])
        actual = hashlib.sha256(raw).hexdigest()
        if actual != row["digests"]["sha256"] or len(raw) != row["size"]:
            raise ValueError("runtime_PyPI_hash_mismatch")
        path = args.out / row["filename"]
        path.write_bytes(raw)
        with zipfile.ZipFile(path) as archive:
            name = next(name for name in archive.namelist() if name.endswith(".dist-info/METADATA"))
            message = message_from_bytes(archive.read(name))
            sources = []
            for name in archive.namelist():
                if name.endswith(("assets.py", "__init__.py")) and name.count("/") <= 2:
                    content = archive.read(name).decode("utf-8", errors="replace")
                    if any(term in content for term in ("ASSET_REVISION", "0.1.1", "ASSETS_PATH")):
                        target = args.out / (name.replace("/", "_") + ".txt")
                        target.write_text(content, encoding="utf-8")
                        sources.append(str(target))
        reports.append(
            dict(
                filename=path.name,
                bytes=len(raw),
                sha256=actual,
                url=row["url"],
                requires_python=message["Requires-Python"],
                requires_dist=message.get_all("Requires-Dist", []),
                inspected_source_files=sources,
                installed=False,
            )
        )
    (args.out / "review.json").write_text(json.dumps(reports, indent=2), encoding="utf-8")
    print(json.dumps(reports))


if __name__ == "__main__":
    main()
