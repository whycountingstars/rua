import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SNAPSHOT = ROOT / "runs/A_robot_campaign_20261212_v1/snapshot_20261212T105310_metadata"
RESIDENT = SNAPSHOT / "overnight_20261212/resident_v1"


def main():
    results = []
    for skill in (RESIDENT / "cold").iterdir():
        for path in sorted((skill / "campaign/evidence").glob("*/calls.jsonl")):
            counterpart = RESIDENT / "resident" / path.relative_to(RESIDENT / "cold")
            if not counterpart.exists():
                continue
            first, second = [
                [json.loads(line) for line in p.read_text().splitlines()]
                for p in (path, counterpart)
            ]
            differences = []
            for a, b in zip(first, second, strict=True):
                if a["method"] == "observe":
                    continue
                for key in ("method", "args", "result", "sim_steps"):
                    if a[key] != b[key]:
                        differences.append(dict(i=a["i"], field=key, cold=a[key], resident=b[key]))
            results.append(
                dict(skill=skill.name, episode=path.parent.name, differences=differences)
            )
    out = ROOT / "runs/A_robot_campaign_20261212_v1/resident_development_differences_v1.json"
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps([row for row in results if row["differences"]], indent=2))


if __name__ == "__main__":
    main()
