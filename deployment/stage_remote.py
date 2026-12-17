"""Stage only the pinned inference sources, then start a named setup session."""

import json
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection, stream_command  # noqa: E402


def main():
    repo = "RLinf/RLinf-Pi05-LIBERO-130-fullshot-SFT"
    revision = "6222623f635769bfc73c9472e29fab9b7fd8e027"
    with urllib.request.urlopen(
        f"https://huggingface.co/api/models/{repo}/revision/{revision}?blobs=true", timeout=30
    ) as response:
        metadata = json.load(response)
    manifest = {
        "repo": repo,
        "revision": revision,
        "files": [
            {"name": x["rfilename"], "size": x["size"], "sha256": x.get("lfs", {}).get("sha256")}
            for x in metadata["siblings"]
            if x["rfilename"] != "optimizer.pt"
        ],
    }
    manifest_path = ROOT / "deployment/checkpoint_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    archive = ROOT / "deployment/source.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        for name in ("RPent", "openpi"):
            directory = ROOT / "external" / name
            for path in directory.rglob("*"):
                relative = path.relative_to(directory)
                if path.is_file() and not any(
                    p in {".git", "__pycache__"} or p.endswith(".egg-info") for p in relative.parts
                ):
                    tar.add(path, arcname=f"{name}/{relative.as_posix()}")
    remote = "/home/wangxiaoyu/rua"
    with node_connection() as node:
        if stream_command(node, f"mkdir -p {remote}"):
            raise SystemExit("Remote directory preparation failed")
        files = {
            archive: "source.tar.gz",
            ROOT / "deployment/remote_setup.sh": "remote_setup.sh",
            ROOT / "deployment/download_checkpoint.py": "download_checkpoint.py",
            ROOT / "deployment/parallel_checkpoint.py": "parallel_checkpoint.py",
            manifest_path: "checkpoint_manifest.json",
            ROOT / "deployment/wheels/rpent_rlinf-0.3.0-py3-none-any.whl": (
                "rpent_rlinf-0.3.0-py3-none-any.whl"
            ),
        }
        with node.open_sftp() as sftp:
            for source, name in files.items():
                sftp.put(str(source), f"{remote}/{name}")
        raise SystemExit(
            stream_command(
                node,
                "bash -s",
                (ROOT / "deployment/remote_start_setup.sh").read_text(encoding="utf-8"),
            )
        )


if __name__ == "__main__":
    main()
