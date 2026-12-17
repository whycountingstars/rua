import argparse
import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from packaging.requirements import Requirement
from packaging.tags import compatible_tags, cpython_tags
from packaging.utils import canonicalize_name, parse_wheel_filename


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--torch-metadata", type=Path, required=True)
    parser.add_argument("--existing-inventory", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    data = json.loads(args.torch_metadata.read_bytes())
    prior = json.loads(args.existing_inventory.read_bytes())["wheels"]
    platforms = [f"manylinux_2_{minor}_x86_64" for minor in range(28, 4, -1)]
    platforms.extend(
        ["manylinux2014_x86_64", "manylinux2010_x86_64", "manylinux1_x86_64", "linux_x86_64"]
    )
    tags = list(cpython_tags((3, 10), ["cp310"], platforms))
    tags.extend(compatible_tags((3, 10), "cp310", platforms))
    rank = {tag: index for index, tag in enumerate(tags)}
    pins = {
        "filelock": "3.16.1",
        "sympy": "1.13.3",
        "jinja2": "3.1.4",
        "fsspec": "2024.10.0",
        "mpmath": "1.3.0",
        "MarkupSafe": "2.1.5",
    }
    wanted = {}
    for text in data["info"]["requires_dist"]:
        requirement = Requirement(text)
        if "extra ==" in str(requirement.marker):
            continue
        if any(
            canonicalize_name(row["name"]) == canonicalize_name(requirement.name)
            and row["version"] in requirement.specifier
            for row in prior
        ):
            continue
        exact = [
            specifier.version for specifier in requirement.specifier if specifier.operator == "=="
        ]
        wanted[requirement.name] = exact[0] if exact else pins[requirement.name]
    wanted.update(
        {name: version for name, version in pins.items() if name in {"mpmath", "MarkupSafe"}}
    )

    def one(pair):
        name, version = pair
        url = f"https://pypi.org/pypi/{name}/{version}/json"
        with urllib.request.urlopen(url, timeout=25) as response:
            raw = response.read()
        (args.out / (name + "_metadata.json")).write_bytes(raw)
        metadata = json.loads(raw)
        choices = []
        for item in metadata["urls"]:
            if not item["filename"].endswith(".whl"):
                continue
            _, _, _, wheel_tags = parse_wheel_filename(item["filename"])
            positions = [rank[tag] for tag in wheel_tags if tag in rank]
            if positions:
                choices.append((min(positions), item))
        if not choices:
            raise ValueError("cp310_Linux_wheel_missing:" + name)
        item = min(choices, key=lambda choice: choice[0])[1]
        return dict(
            name=name,
            version=version,
            filename=item["filename"],
            url=item["url"],
            bytes=item["size"],
            sha256=item["digests"]["sha256"],
            source=url,
        )

    with ThreadPoolExecutor(max_workers=5) as pool:
        items = list(pool.map(one, wanted.items()))
    (args.out / "manifest.json").write_text(json.dumps(items, indent=2), encoding="utf-8")
    summary = dict(
        files=len(items),
        bytes=sum(item["bytes"] for item in items),
        packages=[item["name"] for item in items],
        source="PyPI_torch2.8_metadata_pending_exact_local_cu128_wheel_crosscheck",
    )
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
