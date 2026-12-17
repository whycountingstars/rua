import hashlib
import json
import shutil
import tarfile
from pathlib import Path


def main():
    root = Path("/home/wangxiaoyu/rua/robot_campaign_20261211")
    run = root / "overnight_20261212"
    archive = run / "B_official_libero_assets.tar.gz"
    expected = "cb76bc9e61920138fa8e5e8d82bf20120b2119eecf591106a86e132af9dc75db"
    actual = hashlib.sha256()
    with archive.open("rb") as handle:
        while block := handle.read(8 * 1024 * 1024):
            actual.update(block)
    if actual.hexdigest() != expected:
        raise ValueError("official_assets_archive_sha_mismatch")
    original = Path("/home/wangxiaoyu/rua/worker_b8/LIBERO-PRO")
    source_manifest = original.parent / "files.json"
    if hashlib.sha256(source_manifest.read_bytes()).hexdigest() != (
        "36a897129980fdf0406ace82daeb493fbc10c7c2b9b27715f8e3a11a41b3c92a"
    ):
        raise ValueError("B8_source_manifest_mismatch")
    sources = json.loads(source_manifest.read_bytes())
    for row in sources:
        if hashlib.sha256((original / row["name"]).read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError("B8_original_source_mismatch:" + row["name"])
    out = run / "fast_libero_overlay_v1"
    out.mkdir(exist_ok=False)
    package = out / "LIBERO-PRO"
    shutil.copytree(original, package)
    target = package / "liberopro/liberopro"
    manifest_bytes = (root / "official_libero_assets_manifest.json").read_bytes()
    if hashlib.sha256(manifest_bytes).hexdigest() != (
        "e0575dbb0c24c80d24844dd8d1910773bc20eef6f5d9fc297c8890c3ced918fe"
    ):
        raise ValueError("external_asset_manifest_sha_mismatch")
    full_manifest = json.loads(manifest_bytes)
    manifest = [row for row in full_manifest if not row.get("omitted_nonruntime")]
    expected_files = {row["path"]: row for row in manifest}
    md5_path = run / "fast_official_source/harness/scripts/setup/libero-pro-assets.md5"
    md5s = {}
    for line in md5_path.read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        md5s[name.lstrip("*.").lstrip("/")] = digest
    extracted = []
    overwritten = []
    embedded_manifest_checked = False
    with tarfile.open(archive) as tar:
        for member in tar:
            if member.isfile() and member.name == "manifest.json":
                embedded = json.loads(tar.extractfile(member).read())
                omitted = [row for row in embedded if row.get("omitted_nonruntime")]
                runtime = [row for row in embedded if not row.get("omitted_nonruntime")]
                if (
                    embedded_manifest_checked
                    or embedded != full_manifest
                    or runtime != manifest
                    or len(omitted) != 1
                    or omitted[0].get("path") != ".gitattributes"
                ):
                    raise ValueError("embedded_asset_manifest_mismatch")
                embedded_manifest_checked = True
                continue
            if not member.isfile() or member.name not in expected_files:
                raise ValueError("unregistered_asset_member:" + member.name)
            path = (target / member.name).resolve()
            if not path.is_relative_to(target.resolve()) or not member.name.startswith("assets/"):
                raise ValueError("asset_path_escape")
            data = tar.extractfile(member).read()
            row = expected_files[member.name]
            reference = member.name.removeprefix("assets/")
            if (
                len(data) != row["bytes"]
                or hashlib.sha256(data).hexdigest() != row["sha256"]
                or hashlib.md5(data).hexdigest() != row["expected_md5"]
                or md5s.get(reference) != row["expected_md5"]
            ):
                raise ValueError("asset_original_reference_mismatch:" + member.name)
            if path.is_file():
                overwritten.append(
                    dict(
                        path=member.name,
                        previous_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                        new_sha256=row["sha256"],
                    )
                )
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            extracted.append(member.name)
    if (
        not embedded_manifest_checked
        or len(extracted) != 864
        or set(extracted) != set(expected_files)
    ):
        raise ValueError("asset_member_coverage_mismatch")
    for row in manifest:
        if hashlib.sha256((target / row["path"]).read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError("extracted_asset_sha_mismatch")
    changed_sources = []
    for row in sources:
        actual = hashlib.sha256((package / row["name"]).read_bytes()).hexdigest()
        if actual != row["sha256"]:
            if not row["name"].startswith("liberopro/liberopro/assets/"):
                raise ValueError("nonasset_source_changed:" + row["name"])
            changed_sources.append(row["name"])
    config = out / "libero_config"
    config.mkdir()
    (config / "config.yaml").write_text(
        f"assets: {target}/assets\nbddl_files: {target}/bddl_files\n"
        f"benchmark_root: {target}\ninit_states: {target}/init_files\n"
        "datasets: /home/wangxiaoyu/rua/worker_b8/datasets\n"
    )
    report = dict(
        status="passed",
        source=str(package),
        config=str(config),
        original_source_manifest_sha256=hashlib.sha256(source_manifest.read_bytes()).hexdigest(),
        source_files_checked=len(sources),
        official_assets_checked=len(extracted),
        archive_sha256=expected,
        reference_md5_sha256=hashlib.sha256(md5_path.read_bytes()).hexdigest(),
        overwritten_assets=overwritten,
        changed_source_package_asset_files=changed_sources,
        nonasset_source_unchanged=True,
        original_B8_unchanged=True,
        source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    )
    (run / "fast_libero_overlay_build_v1.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report))


if __name__ == "__main__":
    main()
