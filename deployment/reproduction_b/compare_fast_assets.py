import argparse
import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REVISIONS = {
    "CompileOnce": "3dc3b798668feb99ac61cc9086d84cbcc3d79186",
    "FastRUA": "c15cc97be71e35244b6605d2d84c187f8565cc4d",
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)

    def fetch(item):
        label, revision = item
        url = f"https://huggingface.co/api/datasets/TianxingChen/RoboTwin2.0/revision/{revision}?blobs=true"
        request = urllib.request.Request(url, headers={"User-Agent": "rua-B-asset-identity"})
        with urllib.request.urlopen(request, timeout=30) as response:
            data = response.read()
        (args.out / (label + ".raw.json")).write_bytes(data)
        payload = json.loads(data)
        return label, {row["rfilename"]: row for row in payload["siblings"]}

    with ThreadPoolExecutor(max_workers=2) as pool:
        sources = dict(pool.map(fetch, REVISIONS.items()))
    comparisons = []
    for name in ("objects.zip", "embodiments.zip", "background_texture.zip"):
        left, right = sources["CompileOnce"].get(name), sources["FastRUA"].get(name)
        a = (left or {}).get("lfs", {})
        b = (right or {}).get("lfs", {})
        comparisons.append(
            dict(
                name=name,
                original=a,
                fast=b,
                same_published_bytes=bool(a.get("sha256")) and a == b,
                same_sha256=bool(a.get("sha256")) and a.get("sha256") == b.get("sha256"),
                same_size=a.get("size") == b.get("size") if a and b else False,
            )
        )
    report = dict(
        scope="published_archive_byte_identity_only_not_remote_extracted_content_or_layout_equivalence",
        revisions=REVISIONS,
        comparisons=comparisons,
        whole_file_SHA_still_required_before_reusing_local_archive=True,
        snapshot_metadata_must_keep_actual_revision_and_identity=True,
    )
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
