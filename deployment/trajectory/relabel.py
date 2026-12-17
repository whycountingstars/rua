import argparse
import hashlib
import json
import shutil
import sys
from collections import Counter
from pathlib import Path

from labels_v2 import labeller_for

sys.path.insert(0, str(Path(__file__).absolute().parents[1] / "perception"))
from dataset import read_jsonl, write_json, write_jsonl  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    source, out = args.source.absolute(), args.out.absolute()
    if not (source / "audit.json").exists():
        parser.error("Source must have a completed trajectory audit")
    rows = read_jsonl(source / "truth.jsonl")
    manifest = read_jsonl(source / "manifest.jsonl")
    model = labeller_for("v2")
    changed, states, events = [], Counter(), Counter()
    for row in rows:
        previous = row["temporal"]
        row["temporal"] = model.update(row)
        if (previous["state"], previous["events"]) != (
            row["temporal"]["state"],
            row["temporal"]["events"],
        ):
            changed.append(
                dict(
                    step=row["control_step"],
                    old_state=previous["state"],
                    new_state=row["temporal"]["state"],
                    old_events=previous["events"],
                    new_events=row["temporal"]["events"],
                )
            )
        states[row["temporal"]["state"]] += 1
        events.update(row["temporal"]["events"])
    out.mkdir(parents=True, exist_ok=False)
    for folder in ("inputs", "labels"):
        shutil.copytree(source / folder, out / folder)
    for name in ("robot_stream.jsonl", "config.json", "stages.json", "perturbations.json"):
        if (source / name).exists():
            shutil.copyfile(source / name, out / name)
    write_jsonl(out / "truth.jsonl", rows)
    write_jsonl(out / "manifest.jsonl", manifest)
    by_step = {r["control_step"]: r["temporal"] for r in rows}
    for sample in manifest:
        path = out / sample["annotation"]
        label = json.loads(path.read_text())
        temporal = by_step[sample["input"]["frame_id"]]
        label["temporal"] = temporal
        label["temporal_state"] = temporal["state"]
        write_json(path, label)
    result = json.loads((source / "result.json").read_text())
    result.update(
        annotation_version="v2",
        temporal_states=dict(states),
        events=dict(events),
        relabel_source=str(source),
        relabel_source_truth_sha256=hashlib.sha256(
            (source / "truth.jsonl").read_bytes()
        ).hexdigest(),
        relabeller_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        labeller_sha256=hashlib.sha256(
            (Path(__file__).parent / "labels_v2.py").read_bytes()
        ).hexdigest(),
    )
    write_json(out / "result.json", result)
    comparison = dict(
        status="passed",
        annotation_version="v2",
        records=len(rows),
        changes=changed,
        changed_records=len(changed),
        source=str(source),
        image_pixels_preserved=True,
        training_ready=False,
    )
    write_json(out / "relabel_comparison.json", comparison)
    print(json.dumps({k: v for k, v in comparison.items() if k != "changes"}, indent=2))


if __name__ == "__main__":
    main()
