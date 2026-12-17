import argparse
import concurrent.futures
import hashlib
import io
import json
import tarfile
import urllib.request
from pathlib import Path


def download(url):
    request = urllib.request.Request(url, headers={"User-Agent": "RUA-reproduction-audit/1.0"})
    with urllib.request.urlopen(request, timeout=45) as response:
        return response.read()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, required=True)
    args = parser.parse_args()
    evidence, source_root = args.evidence.resolve(), args.source_root.resolve()
    source_root.mkdir(parents=True, exist_ok=True)
    receipts = []
    for name, target in (
        ("logiv", "B_LOGIV"),
        ("compile", "B_CompileOnce"),
        ("fast_rua", "B_FastRUA"),
    ):
        commit_data = json.loads((evidence / f"{name}_commit.body").read_bytes())
        tree = json.loads(
            (evidence.parent / "network_pinned" / f"{name}_pinned_tree.body").read_bytes()
        )
        assert tree["sha"] == commit_data["commit"]["tree"]["sha"]
        commit = commit_data["sha"]
        repo = commit_data["html_url"].split("https://github.com/")[1].split("/commit/")[0]
        destination = source_root / target
        destination.mkdir(exist_ok=False)
        expected = {f["path"]: f for f in tree["tree"] if f["type"] == "blob"}
        if name == "compile":
            archive = download(f"https://codeload.github.com/{repo}/tar.gz/{commit}")
            (evidence.parent / f"{name}_{commit}.tar.gz").write_bytes(archive)
            with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as handle:
                for member in handle.getmembers():
                    if not member.isfile():
                        continue
                    relative = "/".join(member.name.split("/")[1:])
                    path = (destination / relative).resolve()
                    assert path.is_relative_to(destination)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(handle.extractfile(member).read())
        else:
            if name == "logiv":
                paths = [p for p, f in expected.items() if f.get("size", 0) < 500_000]
            else:
                paths = [
                    p
                    for p in expected
                    if (
                        p
                        in {
                            "README.md",
                            "LICENSE",
                            "NOTICE",
                            "pyproject.toml",
                            "harness/requirements.txt",
                        }
                        or p.startswith("docs/getting_started/")
                        or p
                        in {
                            "examples/eval/eval_libero.sh",
                            "examples/eval/README.md",
                            "serving/serve_vllm.sh",
                            "scripts/install.sh",
                            "harness/scripts/setup/setup_libero.sh",
                            "harness/config/env.example.sh",
                            "sft/README.md",
                            "rl/README.md",
                        }
                    )
                ]

            def obtain(path, repo=repo, commit=commit, destination=destination):
                raw = download(f"https://raw.githubusercontent.com/{repo}/{commit}/{path}")
                result = destination / path
                result.parent.mkdir(parents=True, exist_ok=True)
                result.write_bytes(raw)
                return path

            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                list(pool.map(obtain, paths))
        verified = []
        for path in sorted(destination.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(destination).as_posix()
            raw = path.read_bytes()
            git_sha = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
            assert git_sha == expected[rel]["sha"], rel
            verified.append(
                dict(
                    path=rel,
                    git_blob_sha1=git_sha,
                    sha256=hashlib.sha256(raw).hexdigest(),
                    bytes=len(raw),
                )
            )
        receipt = dict(
            repo=repo,
            commit=commit,
            tree_sha=tree["sha"],
            source=str(destination),
            completeness="full_git_tree"
            if name == "compile"
            else "selected_text_sources_media_excluded",
            files=verified,
            file_count=len(verified),
            bytes=sum(x["bytes"] for x in verified),
            no_upstream_code_modified=True,
        )
        (destination / "B_SOURCE_RECEIPT.json").write_text(
            json.dumps(receipt, indent=2), encoding="utf-8"
        )
        receipts.append(receipt)
        print(json.dumps({k: v for k, v in receipt.items() if k != "files"}))
    (evidence.parent / "source_snapshots.json").write_text(
        json.dumps(receipts, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
