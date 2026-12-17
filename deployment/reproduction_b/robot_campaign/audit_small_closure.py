import argparse
import hashlib
import json
import tarfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from email import message_from_bytes
from pathlib import Path

from inventory_offline import inspect_wheel
from packaging.markers import default_environment
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.version import Version


def wheel_metadata(path):
    with zipfile.ZipFile(path) as archive:
        name = next(name for name in archive.namelist() if name.endswith(".dist-info/METADATA"))
        data = message_from_bytes(archive.read(name))
        return dict(
            name=data["Name"],
            version=data["Version"],
            requires=data.get_all("Requires-Dist", []),
            path=str(path),
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    args.root = args.root.resolve()
    args.out.mkdir(parents=True, exist_ok=False)
    prior = json.loads((args.root / "offline_inventory_v2/inventory.json").read_bytes())["wheels"]
    old_hashes = {row["sha256"] for row in prior}
    package = args.root / "small_closure"
    files = sorted((package / "resolved").glob("*.whl"))
    files.extend(sorted((package / "built_pure").glob("*.whl")))
    extra_files = [
        path for path in files if hashlib.sha256(path.read_bytes()).hexdigest() not in old_hashes
    ]
    metadata_directory = args.out / "pypi_metadata"
    metadata_directory.mkdir()
    artifacts = []
    published = [path for path in extra_files if path.parent.name != "built_pure"]
    with ThreadPoolExecutor(max_workers=5) as pool:
        artifacts.extend(
            pool.map(lambda path: inspect_wheel(path, args.root, metadata_directory), published)
        )
    for path in extra_files:
        if path.parent.name == "built_pure":
            with zipfile.ZipFile(path) as archive:
                wheel = next(
                    name for name in archive.namelist() if name.endswith(".dist-info/WHEEL")
                )
                pure = "Root-Is-Purelib: true" in archive.read(wheel).decode()
                if not pure or any(
                    name.endswith((".so", ".pyd", ".dll")) for name in archive.namelist()
                ):
                    raise ValueError("locally_built_wheel_not_pure:" + path.name)
            artifacts.append(
                dict(
                    path=str(path.relative_to(args.root)),
                    sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                    origin="local_pure_build_from_verified_sdist",
                    pure_wheel_verified=True,
                )
            )
    selected = {}
    candidates = [args.root / row["path"] for row in prior] + files
    for path in candidates:
        row = wheel_metadata(path)
        name = canonicalize_name(row["name"])
        if name not in selected or Version(row["version"]) > Version(selected[name]["version"]):
            selected[name] = row
    selected["toppra"] = dict(
        name="toppra",
        version="0.6.3",
        requires=["numpy", "scipy>0.18", "matplotlib"],
        path="verified_sdist_requires_Linux_native_build",
    )
    environment = default_environment()
    environment.update(
        python_version="3.10",
        python_full_version="3.10.22",
        implementation_version="3.10.22",
        os_name="posix",
        sys_platform="linux",
        platform_system="Linux",
        platform_machine="x86_64",
        extra="",
    )
    extras = {name: {""} for name in selected}
    changed = True
    while changed:
        changed = False
        for name, row in selected.items():
            for text in row["requires"]:
                requirement = Requirement(text)
                if requirement.marker and not any(
                    requirement.marker.evaluate(dict(environment, extra=extra))
                    for extra in extras[name]
                ):
                    continue
                target = canonicalize_name(requirement.name)
                if target in selected:
                    new = requirement.extras - extras[target]
                    if new:
                        extras[target].update(new)
                        changed = True
    missing, conflicts = {}, []
    for name, row in selected.items():
        for text in row["requires"]:
            requirement = Requirement(text)
            if requirement.marker and not any(
                requirement.marker.evaluate(dict(environment, extra=extra))
                for extra in extras[name]
            ):
                continue
            target = canonicalize_name(requirement.name)
            if target not in selected:
                missing.setdefault(target, []).append(dict(parent=name, requirement=text))
            elif selected[target]["version"] not in requirement.specifier:
                conflicts.append(
                    dict(parent=name, requirement=text, provided=selected[target]["version"])
                )
    report = dict(
        scope="target_Linux310_metadata_including_requested_extras_not_import_results",
        new_artifacts=len(artifacts),
        artifacts=artifacts,
        all_published_hashes_match=all(row.get("sha256_matches", True) for row in artifacts),
        prior_files_excluded=len(files) - len(extra_files),
        missing=missing,
        version_conflicts=conflicts,
        static_closure_complete=not missing and not conflicts,
        toppra_binary_still_unbuilt=True,
        active_extras={
            name: sorted(values - {""}) for name, values in extras.items() if values != {""}
        },
        selected={name: row["version"] for name, row in selected.items()},
    )
    destination = args.out / "review.json"
    destination.write_text(json.dumps(report, indent=2), encoding="utf-8")
    if args.archive and report["all_published_hashes_match"]:
        with tarfile.open(args.archive, "w") as archive:
            for path in extra_files:
                archive.add(path, arcname="wheels/" + path.name, recursive=False)
            archive.add(destination, arcname="review.json", recursive=False)
            for name in (
                "constraints.txt",
                "requirements.txt",
                "source_receipts.json",
                "pure_build_v2.json",
            ):
                archive.add(package / name, arcname=name, recursive=False)
        receipt = dict(
            path=str(args.archive),
            bytes=args.archive.stat().st_size,
            sha256=hashlib.sha256(args.archive.read_bytes()).hexdigest(),
        )
        args.archive.with_suffix(".sha256.json").write_text(
            json.dumps(receipt, indent=2), encoding="utf-8"
        )
        print(json.dumps(receipt))
    print(
        json.dumps(
            {
                key: report[key]
                for key in (
                    "new_artifacts",
                    "missing",
                    "version_conflicts",
                    "static_closure_complete",
                )
            }
        )
    )


if __name__ == "__main__":
    main()
