import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).absolute().parents[2]
sys.path.insert(0, str(ROOT / "deployment/perception"))
from dataset import split_for  # noqa: E402


def parse_objects(content):
    section = re.search(r"\(:objects\s+(.*?)\n\s*\)", content, re.S)
    if section is None:
        return {}
    result = {}
    for names, category in re.findall(r"([\w\s]+?)\s+-\s+(\w+)(?=\s|$)", section.group(1)):
        for name in names.split():
            result[name] = category
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    bddl_root = ROOT / "external/LIBERO-PRO/liberopro/liberopro/bddl_files"
    needed = {"akita_black_bowl", "plate", "wine_bottle", "cookies", "glazed_rim_porcelain_ramekin"}
    rows = []
    for suite in (
        "libero_object_swap",
        "libero_goal_swap",
        "libero_spatial_swap",
        "libero_10_swap",
    ):
        for path in sorted((bddl_root / suite).glob("*.bddl")):
            content = path.read_text(encoding="utf-8")
            objects = parse_objects(content)
            group = suite + "/bddl:" + hashlib.sha256(path.read_bytes()).hexdigest()
            classes = set(objects.values())
            rows.append(
                dict(
                    suite=suite,
                    bddl=str(path),
                    split_group=group,
                    split=split_for(group),
                    objects=objects,
                    relevant_classes=sorted(classes & needed),
                    repeated_classes=sorted(
                        c for c in classes if list(objects.values()).count(c) > 1
                    ),
                )
            )
    remaining = set(needed)
    selected = []
    candidates = [r for r in rows if r["split"] == "train"]
    while remaining:
        options = sorted(
            candidates, key=lambda r: (-len(set(r["relevant_classes"]) & remaining), r["bddl"])
        )
        if not options or not (set(options[0]["relevant_classes"]) & remaining):
            break
        row = options[0]
        selected.append(row)
        remaining -= set(row["relevant_classes"])
        candidates.remove(row)
    report = dict(
        scope="BDDL metadata scan only, no simulation, data labels or model calls",
        required_missing_positive_classes=sorted(needed),
        suggested_train_families=selected,
        uncovered=sorted(remaining),
        all_families=rows,
        collection_started=False,
        training_started=False,
        gates=[
            "Preserve BDDL family grouping, never move old evaluation families to train",
            "Collect RGB/masks across dynamic views; metadata presence is not visible coverage",
            "Use explicit visible relations for repeated classes; instance suffix alone rejected",
            "Fresh evaluation families needed after this development-stage diagnosis",
        ],
    )
    with args.out.open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(report, indent=2) + "\n")
    print(
        json.dumps(
            {k: report[k] for k in ("suggested_train_families", "uncovered", "collection_started")}
        )
    )


if __name__ == "__main__":
    main()
