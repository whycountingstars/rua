import argparse
import hashlib
import json
import tarfile
from pathlib import Path


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    source = args.project / "external/repro_sources/B_CompileOnce"
    checks, comparisons = [], []
    with tarfile.open(args.archive) as archive:
        names = archive.getnames()
        manifest_name = next(name for name in names if name.endswith("manifest.json"))
        manifest = json.load(archive.extractfile(manifest_name))
        for item in manifest:
            data = archive.extractfile(item["path"]).read()
            checks.append(
                dict(
                    path=item["path"],
                    sha256=sha(data),
                    manifest_matches=sha(data) == item["sha256"],
                )
            )
        for branch, candidate in (("F", "F"), ("R", "R")):
            runtime_prefix = branch + "_pilot/runtime/"
            runtime = json.load(archive.extractfile(runtime_prefix + "MANIFEST.json"))
            for name, expected in runtime["files"].items():
                data = archive.extractfile(runtime_prefix + name).read()
                comparisons.append(
                    dict(
                        path=runtime_prefix + name,
                        published_manifest_matches=sha(data) == expected,
                        local_upstream_matches=data == (source / "runtime" / name).read_bytes(),
                    )
                )
            prefix = f"{branch}_pilot/campaign/candidates/{candidate}/"
            frozen = source / "frozen_skills/move_can_pot_d885e5"
            for name in ("MANIFEST.json", "SKILL.md", "skills.py", "perception.py"):
                data = archive.extractfile(prefix + name).read()
                comparisons.append(
                    dict(
                        path=prefix + name,
                        local_upstream_matches=data == (frozen / name).read_bytes(),
                    )
                )
            joined = "\0".join(
                archive.extractfile(prefix + name).read().decode("utf-8")
                for name in ("skills.py", "perception.py", "SKILL.md")
            )
            package_sha = sha(joined.encode("utf-8"))
            comparisons.append(
                dict(
                    branch=branch,
                    package_sha256=package_sha,
                    episode_package_matches=package_sha
                    == "3e32f4d440b257de9c40bbea2e599ac368b1a3649e87208513bf09fd90b5ee1d",
                )
            )
    report = dict(
        scope="B_independent_current_remote_source_snapshot_vs_frozen_official_source",
        archive=str(args.archive),
        archive_sha256=sha(args.archive.read_bytes()),
        files_checked=len(checks),
        files=checks,
        source_comparisons=comparisons,
        all_manifest_hashes_match=all(item["manifest_matches"] for item in checks),
        all_upstream_bytes_match=all(
            item.get("local_upstream_matches", True)
            and item.get("published_manifest_matches", True)
            and item.get("episode_package_matches", True)
            for item in comparisons
        ),
        limitation="Snapshot taken after episodes; original worker preexecution hash checks "
        "support provenance but this is not contemporaneous third-party attestation",
    )
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                key: report[key]
                for key in (
                    "files_checked",
                    "all_manifest_hashes_match",
                    "all_upstream_bytes_match",
                )
            }
        )
    )


if __name__ == "__main__":
    main()
