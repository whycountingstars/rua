import math
import re


def compact_prompt(data):
    return (
        f"Locate {data['target_id']}: {data['query']}. "
        "Return exactly V x y if visible, A if absent, or U if occluded or unsure. "
        "For V, x and y are numbers in [0,1] on a visible interior target pixel: "
        "x=col/(width-1), y=row/(height-1). Example syntax: V 0.25 0.60. "
        "No bounding box, object name, punctuation, explanation, 3D or actions."
    )


def parse_compact(raw):
    if not isinstance(raw, str):
        raise ValueError("Expected text")
    text = raw.strip()
    if text in {"A", "U"}:
        return dict(visibility="absent" if text == "A" else "unknown", anchor_xy_norm=None)
    number = r"(?:0(?:\.\d+)?|1(?:\.0+)?)"
    match = re.fullmatch(rf"V ({number}) ({number})", text)
    if match is None:
        raise ValueError("Expected only V x y, A or U")
    point = [float(match.group(1)), float(match.group(2))]
    if not all(math.isfinite(v) and 0 <= v <= 1 for v in point):
        raise ValueError("Coordinates out of range")
    return dict(visibility="visible", anchor_xy_norm=point)


def score_point(selection, label, mask):
    visible = bool(mask.any())
    predicted = selection["visibility"] == "visible"
    hit = False
    if visible and predicted:
        x, y = selection["anchor_xy_norm"]
        height, width = mask.shape
        hit = bool(mask[round(y * (height - 1)), round(x * (width - 1))])
    correct = (
        hit
        if visible
        else selection["visibility"] == ("absent" if not label["in_scene"] else "unknown")
    )
    return dict(
        anchor_on_target=hit,
        truth_visible=visible,
        false_visible=not visible and predicted,
        semantic_correct=correct,
    )
