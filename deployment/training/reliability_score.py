import math
from collections import defaultdict

import cv2
import numpy as np


def wilson(hits, total):
    if not total:
        return [None, None]
    z = 1.959963984540054
    fraction = hits / total
    scale = 1 + z * z / total
    center = (fraction + z * z / (2 * total)) / scale
    half = z * math.sqrt(fraction * (1 - fraction) / total + z * z / (4 * total * total)) / scale
    return [max(0, center - half), min(1, center + half)]


def mask_anchor(mask):
    if not mask.any():
        return None
    padded = np.pad(mask.astype(np.uint8), 1)
    distance = cv2.distanceTransform(padded, cv2.DIST_L2, 5)[1:-1, 1:-1]
    y, x = np.unravel_index(distance.argmax(), distance.shape)
    return [int(x), int(y)]


def score_frame(row, truth, detections, threshold):
    by_class = defaultdict(list)
    for detection in detections:
        if detection["confidence"] >= threshold:
            by_class[detection["category"]].append(detection)
    for group in by_class.values():
        group.sort(key=lambda p: (p["bbox_xyxy"][0] + p["bbox_xyxy"][2], p["bbox_xyxy"][1]))
    visible = defaultdict(list)
    for item in row["instances"]:
        if item["visible_pixels"]:
            visible[item["category"]].append(item)
    details = []
    for category, items in visible.items():
        items.sort(key=lambda p: (p["bbox_xyxy"][0] + p["bbox_xyxy"][2], p["bbox_xyxy"][1]))
        for rank, item in enumerate(items):
            candidates = by_class[category]
            chosen = candidates[rank] if rank < len(candidates) else None
            anchor = None if chosen is None else chosen["anchor_xy"]
            hit = bool(anchor is not None and truth[anchor[1], anchor[0]] == item["mask_id"])
            details.append(
                dict(
                    frame_id=row["frame_id"],
                    target=item["target"],
                    category=category,
                    query=(
                        f"{category.replace('_', ' ')}, visible instance {rank + 1} "
                        "from left in this image"
                    ),
                    query_rank=rank,
                    split_group=row["split_group"],
                    camera=row["camera"],
                    visible_pixels=item["visible_pixels"],
                    duplicate_class=len(items) > 1,
                    hit=hit,
                    refused=anchor is None,
                    anchor_xy=anchor,
                    confidence=None if chosen is None else chosen["confidence"],
                )
            )
    return details


def summarize(details):
    groups = {}
    for field in ["category", "camera", "split_group", "duplicate_class"]:
        grouped = defaultdict(list)
        for row in details:
            grouped[str(row[field])].append(row)
        groups[field] = {name: counts(values) for name, values in sorted(grouped.items())}
    return dict(**counts(details), breakdown=groups)


def counts(details):
    total = len(details)
    hits = sum(r["hit"] for r in details)
    refused = sum(r["refused"] for r in details)
    return dict(
        visible_queries=total,
        hits=hits,
        hit_rate=hits / total if total else None,
        refused=refused,
        prediction_coverage=(total - refused) / total if total else None,
        wilson95_query_iid=wilson(hits, total),
        uncertainty_note=(
            "Queries share images/scene families; IID Wilson is descriptive, "
            "not independent-scene certification"
        ),
    )
