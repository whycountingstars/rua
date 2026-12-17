import hashlib
import json
import shutil
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path("/home/wangxiaoyu/rua/robot_campaign_20261211")
PREFIX = Path("/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211/cuda128")
SOURCES = {
    "cuda_nvcc": (
        "cuda_nvcc/linux-x86_64/cuda_nvcc-linux-x86_64-12.8.93-archive.tar.xz",
        "9961b3484b6b71314063709a4f9529654f96782ad39e72bf1e00f070db8210d3",
    ),
    "cuda_cudart": (
        "cuda_cudart/linux-x86_64/cuda_cudart-linux-x86_64-12.8.90-archive.tar.xz",
        "8d566b5fe745c46842dc16945cf36686227536decd2302c372be86da37faca68",
    ),
    "cuda_cccl": (
        "cuda_cccl/linux-x86_64/cuda_cccl-linux-x86_64-12.8.90-archive.tar.xz",
        "0740e9e01e4f15e17c5ab8d68bba4f8ec0eb6b84edccba4ac45112d2d2174e4b",
    ),
}


def main():
    receipts = []
    for name, (relative, digest) in SOURCES.items():
        target = ROOT / "downloads" / Path(relative).name
        if not target.exists() or hashlib.sha256(target.read_bytes()).hexdigest() != digest:
            with urllib.request.urlopen(
                "https://developer.download.nvidia.com/compute/cuda/redist/" + relative, timeout=90
            ) as response:
                with target.open("wb") as handle:
                    shutil.copyfileobj(response, handle)
        if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
            raise ValueError("toolkit_hash_mismatch:" + name)
        with tarfile.open(target) as archive:
            for member in archive.getmembers():
                relative_path = Path(*Path(member.name).parts[1:])
                destination = PREFIX / relative_path
                if not destination.resolve().is_relative_to(PREFIX.resolve()):
                    raise ValueError("toolkit_path_escape")
                if member.isdir():
                    destination.mkdir(parents=True, exist_ok=True)
                elif member.isfile():
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    with archive.extractfile(member) as source, destination.open("wb") as output:
                        shutil.copyfileobj(source, output)
                    destination.chmod(member.mode)
                elif member.issym():
                    if (
                        not (destination.parent / member.linkname)
                        .resolve()
                        .is_relative_to(PREFIX.resolve())
                    ):
                        raise ValueError("toolkit_symlink_escape")
                    if not destination.is_symlink():
                        destination.symlink_to(member.linkname)
        receipts.append(dict(component=name, sha256=digest, verified=True))
        print(json.dumps(receipts[-1]), flush=True)
    (ROOT / "toolkit_verified.json").write_text(json.dumps(receipts, indent=2))


if __name__ == "__main__":
    main()
