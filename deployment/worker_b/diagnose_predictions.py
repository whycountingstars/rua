import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "deployment/perception"))
from dataset import load_dataset  # noqa: E402


def main():
    plan = json.loads((ROOT / "runs/B_plan_20261203/plan.json").read_text())
    data, samples = load_dataset(Path(plan["dataset"]) / "manifest.jsonl")
    samples = {s["sample_id"]: s for s in samples}
    out = ROOT / "runs/B_visual_20261203"
    predictions = [json.loads(x) for x in (out / "predictions.jsonl").read_text().splitlines()]
    counts = Counter()
    for prediction in predictions:
        sample = samples[prediction["sample_id"]]
        label = json.loads((data / sample["annotation"]).read_text())
        mask = np.load(data / label["mask"], allow_pickle=False)["mask"].astype(bool)
        try:
            selected = json.loads(prediction["selection"])
            x, y = selected["anchor_xy_norm"]
        except (ValueError, TypeError, KeyError):
            continue
        if not all(isinstance(v, (float, int)) and 0 <= v <= 1 for v in [x, y]):
            continue
        h, w = mask.shape
        hit = bool(mask[round(y * (h - 1)), round(x * (w - 1))])
        swapped = bool(mask[round(x * (h - 1)), round(y * (w - 1))])
        counts["anchors"] += 1
        counts["hits"] += hit
        counts["swapped_hits"] += swapped
        counts["errors_rescued_by_swap"] += not hit and swapped
        counts["correct_broken_by_swap"] += hit and not swapped
    result = dict(
        posthoc_diagnostic_only=True,
        not_a_replacement_score=True,
        counts=dict(counts),
        interpretation=(
            "A coordinate swap cannot repair the general failure pattern; "
            "no predictions were changed. Raw anchors include invalid selections."
        ),
    )
    with (out / "coordinate_diagnostic.json").open("x") as stream:
        stream.write(json.dumps(result, indent=2))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
