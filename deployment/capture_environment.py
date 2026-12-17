"""Save reproducible versions, external diffs and the supplied archive identity."""

import hashlib
import importlib.metadata
import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    directory = ROOT / "deployment/records"
    patches = ROOT / "deployment/patches"
    directory.mkdir(exist_ok=True)
    patches.mkdir(exist_ok=True)
    report = {"python": sys.version, "executable": sys.executable, "external": {}, "versions": {}}
    for name in ("RPent", "LIBERO", "LIBERO-PRO", "openpi"):
        repo = ROOT / "external" / name
        revision = subprocess.check_output(
            ["git", "-C", str(repo), "rev-parse", "HEAD"], text=True
        ).strip()
        report["external"][name] = revision
        diff = subprocess.check_output(
            ["git", "-C", str(repo), "diff", "--binary", "--no-ext-diff"]
        )
        (patches / f"{name}-local.patch").write_bytes(diff)
    for name in (
        "pyrualean",
        "mujoco",
        "robosuite",
        "numpy",
        "torch",
        "rpent-rlinf",
        "rpent-libero",
        "rpent-liberopro",
        "mcp",
        "portalocker",
    ):
        report["versions"][name] = importlib.metadata.version(name)
    original = ROOT.parent / "rua-main.zip"
    if original.is_file():
        report["input_zip_sha256"] = hashlib.sha256(original.read_bytes()).hexdigest()
        with zipfile.ZipFile(original) as archive:
            changed = []
            for item in archive.infolist():
                if item.is_dir():
                    continue
                path = ROOT / Path(item.filename).relative_to("rua-main")
                if path.is_file() and path.read_bytes() != archive.read(item):
                    changed.append(path.relative_to(ROOT).as_posix())
            report["changed_from_zip"] = changed
    (directory / "environment.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    frozen = subprocess.check_output(
        [sys.executable, "-m", "pip", "freeze", "--exclude-editable"], text=True
    )
    # The RLinf distribution declares training packages irrelevant to this local profile.
    frozen = (
        "\n".join(
            line for line in frozen.splitlines() if not line.lower().startswith("rpent-rlinf")
        )
        + "\n"
    )
    (ROOT / "deployment/requirements-local.windows.lock.txt").write_text(frozen, encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
