import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from dataset import load_dataset, read_jsonl, write_json, write_jsonl
from evaluate import score_selection

sys.path.insert(0, str(Path(__file__).absolute().parents[1] / "coder4b"))
from observation import validate_selection  # noqa: E402


def parse_diagnostic(text):
    if not isinstance(text, str):
        return None, "nontext"
    try:
        result = json.loads(text)
        validate_selection(result)
        return result, "strict"
    except (ValueError, TypeError, KeyError):
        match = re.fullmatch(r"\s*```(?:json)?\s*([\s\S]*?)\s*```\s*", text)
        if match:
            try:
                result = json.loads(match.group(1))
                validate_selection(result)
                return result, "fence_only_diagnostic"
            except (ValueError, TypeError, KeyError):
                pass
    return None, "invalid"


def review(root, samples, predictions):
    expected = {s["sample_id"]: s for s in samples}
    image_masks = defaultdict(dict)
    for sample in samples:
        label = json.loads((root / sample["annotation"]).read_text())
        mask = np.load(root / label["mask"], allow_pickle=False)["mask"].astype(bool)
        image_masks[sample["input"]["image"]][label["target_id"]] = mask
    details, categories = [], defaultdict(Counter)
    for prediction in predictions:
        sample = expected[prediction["sample_id"]]
        data = sample["input"]
        if prediction["pixel_sha256"] != data["pixel_sha256"]:
            raise ValueError("Prediction image mismatch")
        label = json.loads((root / sample["annotation"]).read_text())
        mask = image_masks[data["image"]][label["target_id"]]
        selection, parser = parse_diagnostic(prediction.get("selection"))
        wrong_instance = None
        if selection is None:
            category = "invalid_format"
        elif selection["target_id"] != label["target_id"]:
            category = "wrong_target_id"
        elif not mask.any():
            category = (
                "hallucinated_visible_absent"
                if selection["visibility"] == "visible"
                else "correct_absent"
                if selection["visibility"] == "absent"
                else "unresolved_absent"
            )
        elif selection["visibility"] != "visible":
            category = "refused_visible_target"
        else:
            x, y = selection["anchor_xy_norm"]
            row, col = round(y * (mask.shape[0] - 1)), round(x * (mask.shape[1] - 1))
            if mask[row, col]:
                category = "correct_target_pixel"
            else:
                hits = [
                    target
                    for target, other in image_masks[data["image"]].items()
                    if other[row, col]
                ]
                wrong_instance = hits[0] if hits else None
                category = "wrong_visible_instance" if hits else "background_or_unlabelled_occluder"
        scored = score_selection(selection, label, mask) if selection is not None else {}
        temperature = str(prediction["temperature"])
        categories[temperature][category] += 1
        details.append(
            dict(
                sample_id=prediction["sample_id"],
                temperature=prediction["temperature"],
                camera=data["camera"],
                target_id=data["target_id"],
                parser=parser,
                category=category,
                selected_other_instance=wrong_instance,
                truth_visible_pixels=int(mask.sum()),
                truth_area_fraction=float(mask.mean()),
                bbox_iou=scored.get("bbox_iou"),
                diagnostic_semantic_correct=scored.get("semantic_correct", False),
            )
        )
    return dict(
        status="passed",
        requests=len(predictions),
        unique_images=len({expected[p["sample_id"]]["input"]["image"] for p in predictions}),
        categories_by_temperature={t: dict(c) for t, c in categories.items()},
        parser_counts=dict(Counter(d["parser"] for d in details)),
        per_target={
            target: dict(Counter(d["category"] for d in details if d["target_id"] == target))
            for target in sorted({d["target_id"] for d in details})
        },
        limitations=[
            "fence normalization is diagnostic only; official strict scores unchanged",
            "wrong-instance lookup uses all labelled masks in frozen images",
            "6 images/3 task layouts, not population accuracy or causal explanation",
        ],
        details=details,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root, samples = load_dataset(args.manifest)
    result = review(root, samples, read_jsonl(args.predictions))
    args.out.mkdir(parents=True, exist_ok=False)
    write_json(args.out / "report.json", result)
    write_jsonl(args.out / "details.jsonl", result["details"])
    print(json.dumps({k: v for k, v in result.items() if k != "details"}, indent=2))


if __name__ == "__main__":
    main()
