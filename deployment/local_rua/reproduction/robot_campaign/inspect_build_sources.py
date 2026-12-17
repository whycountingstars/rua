import json
import tarfile
from pathlib import Path

ROOT = Path(__file__).absolute().parents[4]
OUT = ROOT / "runs/A_robot_campaign_20261211_v1"


def main():
    results = {}
    for name in ["curobo", "clip", "pytorch3d"]:
        with tarfile.open(OUT / (name + ".tar.gz")) as handle:
            selected = {}
            for member in handle.getmembers():
                if member.name.count("/") == 1 and member.name.rsplit("/", 1)[-1] in {
                    "setup.py",
                    "setup.cfg",
                    "pyproject.toml",
                    "requirements.txt",
                }:
                    selected[member.name] = handle.extractfile(member).read().decode()
        results[name] = selected
    (OUT / "build_source_metadata.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    for package, contents in results.items():
        print(package)
        for name, content in contents.items():
            print(name)
            print(content[:16000])


if __name__ == "__main__":
    main()
