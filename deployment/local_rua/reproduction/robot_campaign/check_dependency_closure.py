import json
from pathlib import Path

from packaging.markers import default_environment
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.version import Version

ROOT = Path(__file__).absolute().parents[4]
SOURCE = ROOT / "runs/B_robot_campaign_20261211_v1/offline_inventory_v2/inventory.json"
OUT = ROOT / "runs/A_robot_campaign_20261211_v1/offline_dependency_gaps.json"


def main():
    data = json.loads(SOURCE.read_bytes())
    versions = {canonicalize_name(row["name"]): row["version"] for row in data["wheels"]}
    environment = default_environment()
    environment.update(
        python_version="3.10",
        python_full_version="3.10.22",
        sys_platform="linux",
        platform_system="Linux",
        platform_machine="x86_64",
        os_name="posix",
        extra="",
    )
    missing, mismatch = {}, []
    for package in data["wheels"]:
        for text in package["requires_dist"] or []:
            requirement = Requirement(text)
            if requirement.marker and not requirement.marker.evaluate(environment):
                continue
            name = canonicalize_name(requirement.name)
            if name not in versions:
                missing.setdefault(name, []).append(dict(parent=package["name"], requirement=text))
            elif requirement.specifier and Version(versions[name]) not in requirement.specifier:
                mismatch.append(
                    dict(parent=package["name"], requirement=text, present=versions[name])
                )
    report = dict(
        scope="wheel_metadata_for_target_linux310_not_import_results",
        missing=missing,
        version_mismatches=mismatch,
    )
    OUT.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
