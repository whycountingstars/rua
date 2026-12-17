import argparse
import hashlib
import json
import zipfile
from email import message_from_bytes
from pathlib import Path

from audit_small_closure import wheel_metadata
from packaging.markers import default_environment
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.version import Version


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as handle:
        while block := handle.read(8 * 1024 * 1024):
            value.update(block)
    return value.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--runtime-files", type=Path, required=True)
    parser.add_argument("--extra-runtime-files", type=Path, nargs="*", default=[])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    args.out.mkdir(parents=True, exist_ok=False)
    large = root / "large_artifacts"
    manifest = json.loads((large / "torch_runtime_v2/manifest.json").read_bytes())
    artifacts, missing_files = [], []
    for item in manifest:
        path = next(
            (
                directory / item["filename"]
                for directory in [args.runtime_files, *args.extra_runtime_files]
                if (directory / item["filename"]).is_file()
            ),
            None,
        )
        if path is None:
            missing_files.append(item["name"])
            continue
        actual = digest(path)
        metadata = wheel_metadata(path)
        with zipfile.ZipFile(path) as archive:
            wheel_name = next(
                name for name in archive.namelist() if name.endswith(".dist-info/WHEEL")
            )
            wheel = message_from_bytes(archive.read(wheel_name))
        artifacts.append(
            dict(
                **item,
                path=str(path.resolve()),
                actual_bytes=path.stat().st_size,
                actual_sha256=actual,
                sha256_matches=actual == item["sha256"],
                size_matches=path.stat().st_size == item["bytes"],
                metadata_matches=(
                    canonicalize_name(metadata["name"]) == canonicalize_name(item["name"])
                    and metadata["version"] == item["version"]
                ),
                tags=wheel.get_all("Tag", []),
                requires=metadata["requires"],
            )
        )
    prior = json.loads((root / "offline_inventory_v2/inventory.json").read_bytes())["wheels"]
    candidates = [root / item["path"] for item in prior]
    for folder in (
        root / "small_closure/resolved",
        root / "small_closure/built_pure",
        large / "torch_priority_ready",
        large / "files",
    ):
        candidates.extend(folder.glob("*.whl"))
    candidates.extend(Path(row["path"]) for row in artifacts)
    selected = {}
    for path in candidates:
        if path.parent == large / "files" and not path.name.startswith("torchvision-"):
            continue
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
        implementation_name="cpython",
        implementation_version="3.10.22",
        platform_python_implementation="CPython",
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
        scope="published_artifact_integrity_and_Linux310_metadata_not_install_or_import",
        target_environment=environment,
        expected_runtime_files=len(manifest),
        present_runtime_files=len(artifacts),
        missing_runtime_files=missing_files,
        artifacts=artifacts,
        all_runtime_integrity_verified=(
            not missing_files
            and all(
                row["sha256_matches"] and row["size_matches"] and row["metadata_matches"]
                for row in artifacts
            )
        ),
        missing_dependencies=missing,
        version_conflicts=conflicts,
        static_closure_complete=not missing and not conflicts and not missing_files,
        selected=selected,
        active_extras={
            name: sorted(values - {""}) for name, values in extras.items() if values != {""}
        },
        limitations=[
            "toppra_only_verified_source_requires_native_Linux_build",
            "cuRobo_and_symbolic_tools_require_separate_build_and_runtime_checks",
            "no_Linux_install_import_GPU_model_or_robot_episode_performed_by_B",
            "wheel_tags_reported_not_proof_of_node_glibc_CUDA_or_driver_compatibility",
        ],
    )
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    constraints = [f"{name}=={row['version']}" for name, row in sorted(selected.items())]
    (args.out / "selected_constraints.txt").write_text("\n".join(constraints) + "\n")
    print(
        json.dumps(
            {
                key: report[key]
                for key in (
                    "present_runtime_files",
                    "all_runtime_integrity_verified",
                    "missing_dependencies",
                    "version_conflicts",
                    "static_closure_complete",
                )
            }
        )
    )


if __name__ == "__main__":
    main()
