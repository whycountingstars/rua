import argparse
import html
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "rua-B-source-freeze"})
    with urllib.request.urlopen(request, timeout=25) as response:
        return response.read()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cuda-metadata", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    artifacts = []
    for name, version in (("torch", "2.8.0+cu128"), ("torchvision", "0.23.0+cu128")):
        url = f"https://download.pytorch.org/whl/cu128/{name}/"
        raw = fetch(url)
        (args.out / (name + "_official_index.html")).write_bytes(raw)
        candidates = []
        for link in re.findall(r'href="([^"]+)"', raw.decode()):
            link = html.unescape(link)
            full = urllib.parse.urljoin(url, link)
            path = urllib.parse.unquote(urllib.parse.urlsplit(full).path)
            filename = Path(path).name
            if (
                filename.startswith(name + "-" + version + "-cp310-cp310-")
                and "x86_64.whl" in filename
                and "manylinux" in filename
            ):
                candidates.append((full, filename))
        if len(candidates) != 1:
            raise ValueError(f"expected_exactly_one_official_wheel:{name}:{candidates}")
        full, filename = candidates[0]
        parsed = urllib.parse.urlsplit(full)
        digest = urllib.parse.parse_qs(parsed.fragment)["sha256"][0]
        download_url = urllib.parse.urlunsplit(parsed._replace(fragment=""))
        request = urllib.request.Request(download_url, headers={"Range": "bytes=0-0"})
        with urllib.request.urlopen(request, timeout=25) as response:
            header = response.headers.get("Content-Range", "")
            size = (
                int(header.rsplit("/", 1)[1])
                if "/" in header
                else int(response.headers["Content-Length"])
            )
        artifacts.append(
            dict(
                name=name,
                filename=filename,
                url=download_url,
                bytes=size,
                sha256=digest,
                source=url,
            )
        )
    cuda = json.loads(args.cuda_metadata.read_bytes())
    (args.out / "A_cuda_metadata_readonly_copy.json").write_bytes(args.cuda_metadata.read_bytes())
    for name in ("cuda_nvcc", "cuda_cudart", "cuda_cccl"):
        item = cuda[name]["linux-x86_64"]
        artifacts.append(
            dict(
                name=name,
                filename=Path(item["relative_path"]).name,
                url="https://developer.download.nvidia.com/compute/cuda/redist/"
                + item["relative_path"],
                bytes=int(item["size"]),
                sha256=item["sha256"],
                source="NVIDIA_CUDA_12.8.1_redistribution_metadata",
            )
        )
    artifacts.append(
        dict(
            name="objects",
            filename="objects.zip",
            bytes=3737778549,
            sha256="6aa56b3cf1e1064f7c809308144da36b00815f8b137fef2d7e4de856f8becf27",
            url="https://huggingface.co/datasets/TianxingChen/RoboTwin2.0/resolve/"
            "3dc3b798668feb99ac61cc9086d84cbcc3d79186/objects.zip",
            source="fixed_HF_revision_3dc3b798668feb99ac61cc9086d84cbcc3d79186_LFS_metadata",
        )
    )
    (args.out / "manifest.json").write_text(
        json.dumps(artifacts, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(artifacts, indent=2))


if __name__ == "__main__":
    main()
