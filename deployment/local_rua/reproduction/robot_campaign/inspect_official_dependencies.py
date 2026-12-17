import hashlib
import json
import tarfile
from pathlib import Path

ROOT = Path(__file__).absolute().parents[4]
OUT = ROOT / "runs/A_robot_campaign_20261211_v1"


def main():
    archive = ROOT / "runs/B_repro_20261211_v1/robotwin-official-6dde571.tar.gz"
    hits = []
    with tarfile.open(archive) as handle:
        for member in handle.getmembers():
            if not member.isfile() or not member.name.endswith((".py", ".txt", ".sh")):
                continue
            content = handle.extractfile(member).read().decode("utf-8", errors="replace")
            lines = [
                dict(line=index, text=line)
                for index, line in enumerate(content.splitlines(), 1)
                if "pytorch3d" in line or "iopath" in line
            ]
            if lines:
                hits.append(dict(file=member.name, matches=lines))
    report = dict(
        archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
        matches=hits,
        scope="source_import_search_not_actual_runtime_import",
    )
    (OUT / "official_optional_dependencies.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
