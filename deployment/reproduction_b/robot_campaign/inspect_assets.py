import argparse
import ast
import hashlib
import json
import urllib.error
import urllib.request
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--official", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    source = args.official / "envs/utils/rand_create_cluttered_actor.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    retained = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name in {"get_all_cluttered_objects", "get_available_cluttered_objects"}
    ]
    info = {
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "metadata_rules": {
            "mandatory": ["objects/objaverse/list.json", "objects/same.json"],
            "objaverse": "ALL item_names/list_of_items and "
            "every referenced URDF/model/mesh dependency",
            "numbered_directories": "ALL numeric_prefix directories and all model_data*.json, "
            "stable true with center/extents create eligible GLB models",
            "filter": "sorted full eligible set minus task actor names and same.json aliases",
            "task_assets": ["060_kitchenpot all base0..6", "105_sauce-can base0,2,4,5,6"],
            "sampling": "uniform sorted class then uniform model id; 10 desired, max 50 failures",
            "minimal_exact_named_set": None,
            "reason": "asset archive metadata not downloaded; "
            "source alone cannot enumerate full set",
        },
        "extracted_readonly_functions": [node.name for node in retained],
        "curobo": {},
    }
    url = "https://api.github.com/repos/NVlabs/curobo/commits/d64c4b0"
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "rua-reproduction-B"})
        with urllib.request.urlopen(request, timeout=20) as response:
            raw = response.read()
        (args.out / "curobo_commit_response.json").write_bytes(raw)
        payload = json.loads(raw)
        info["curobo"] = {
            "url": url,
            "status": "resolved",
            "commit": payload["sha"],
            "tree": payload["commit"]["tree"]["sha"],
            "archive_url": "https://codeload.github.com/NVlabs/curobo/tar.gz/" + payload["sha"],
            "binary_equivalence_verified": False,
        }
    except (urllib.error.URLError, TimeoutError) as error:
        info["curobo"] = {"url": url, "status": "network_failure", "error": str(error)}
    (args.out / "assets_review.json").write_text(
        json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(info["curobo"]))


if __name__ == "__main__":
    main()
