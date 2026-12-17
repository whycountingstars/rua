import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).absolute().parents[2]
OUT = ROOT / "runs/A_parent_candidates_20261209_v1"
sources = {
    "s": ROOT / "runs/A_parent_resolution_20261209_v1/selection.json",
    "m": ROOT / "runs/A_parent_model_m_20261209_v1/selection.json",
    "x": ROOT / "runs/A_parent_model_x_20261209_v1/selection.json",
}
rows = [
    {**row, "model": model}
    for model, path in sources.items()
    for row in json.loads(path.read_bytes())["variants"]
]
eligible = [row for row in rows if row["failures"] == 0 and row["median_s"] <= 0.04]
chosen = max(eligible, key=lambda row: (row["macro_recall"], -row["median_s"]))
result = dict(
    rule="same internal-only best macro parent recall under detector median 40ms",
    selected=chosen,
    all_variants=rows,
    source_sha256={
        model: hashlib.sha256(path.read_bytes()).hexdigest() for model, path in sources.items()
    },
    uses_no_test_predictions_for_choice=True,
    extra_model_comparison_added_after_resolution_test_v3=True,
    next_unanalyzed_test="runs/A_part_official_test_20261209_v4",
)
with (OUT / "global_selection.json").open("x", encoding="utf-8") as handle:
    json.dump(result, handle, indent=2)
print(json.dumps(chosen))
