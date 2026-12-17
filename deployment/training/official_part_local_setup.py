import argparse
import concurrent.futures
import hashlib
import json
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).absolute().parents[2]
OUT = ROOT / "runs/A_official_parts_20261209_v1/local"
OUT.mkdir(parents=True, exist_ok=True)


def download(item):
    name, url, expected = item
    path = OUT / name
    if not path.exists():
        temporary = path.with_suffix(path.suffix + ".partial")
        with urllib.request.urlopen(url, timeout=30) as response, temporary.open("wb") as handle:
            while block := response.read(1024 * 1024):
                handle.write(block)
        temporary.replace(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if expected and digest != expected:
        raise ValueError(f"Official model digest mismatch: {name}")
    if name.endswith(".zip"):
        target = OUT / name[:-4]
        if not target.exists():
            target.mkdir()
            with zipfile.ZipFile(path) as archive:
                for member in archive.infolist():
                    assert (target / member.filename).resolve().is_relative_to(target)
                archive.extractall(target)
    result = {"name": name, "url": url, "bytes": path.stat().st_size, "sha256": digest}
    print(json.dumps(result), flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--partglee", action="store_true")
    args = parser.parse_args()
    items = [
        (
            "paco_r50.pth",
            "https://dl.fbaipublicfiles.com/paco/models/r50_fpn_lvis.pth",
            "f45a7a65ee2e4bab46a4a8e3ce55bb80d4b92a29eb2faf4ef7ea4a649513b5a5",
        ),
        (
            "detectron.zip",
            "https://codeload.github.com/facebookresearch/detectron2/zip/"
            "0703e08a5f589f7503a3fbfce41309c80204eec8",
            None,
        ),
    ]
    if args.partglee:
        items = [
            (
                "PartGLEE_RN50.pth",
                "https://drive.usercontent.google.com/download?"
                "id=1SK0HsYXBcTvprFAxqxH-lgpkgV67B4UZ&export=download&confirm=t",
                "537e222d3db5cd989d962d01ff03bdadb9c1aa0b1bebf07da2b1977dfca25353",
            )
        ]
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(download, items))
    name = "partglee_downloads.json" if args.partglee else "downloads.json"
    (OUT / name).write_text(json.dumps(results, indent=2), encoding="utf-8")
