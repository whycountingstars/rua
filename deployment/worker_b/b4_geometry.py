def fixed_crops(width, height):
    if width < 4 or height < 4:
        raise ValueError("Image too small")
    crop_w, crop_h = round(width * 0.6), round(height * 0.6)
    return [
        (x, y, x + crop_w, y + crop_h)
        for y in (0, height - crop_h)
        for x in (0, width - crop_w)
    ]


def map_detection(detection, crop, width, height, margin=2):
    x0, y0, x1, y1 = crop
    a, b, c, d = detection["bbox_xyxy"]
    if (
        (x0 > 0 and a <= margin)
        or (y0 > 0 and b <= margin)
        or (x1 < width and c >= x1 - x0 - margin)
        or (y1 < height and d >= y1 - y0 - margin)
    ):
        return None
    x, y = detection["anchor_xy"]
    if not (0 <= x < x1 - x0 and 0 <= y < y1 - y0):
        raise ValueError("Crop anchor out of bounds")
    return dict(
        **{k: v for k, v in detection.items() if k not in {"bbox_xyxy", "anchor_xy"}},
        bbox_xyxy=[a + x0, b + y0, c + x0, d + y0],
        anchor_xy=[x + x0, y + y0],
    )


def iou(left, right):
    a, b = max(left[0], right[0]), max(left[1], right[1])
    c, d = min(left[2], right[2]), min(left[3], right[3])
    intersection = max(0, c - a) * max(0, d - b)
    left_area = max(0, left[2] - left[0]) * max(0, left[3] - left[1])
    right_area = max(0, right[2] - right[0]) * max(0, right[3] - right[1])
    union = left_area + right_area - intersection
    return intersection / union if union else 0.0


def class_nms(detections, threshold=0.5):
    remaining = sorted(
        enumerate(detections), key=lambda pair: (-pair[1]["confidence"], pair[0])
    )
    selected = []
    for _, candidate in remaining:
        if any(
            candidate["category"] == old["category"]
            and iou(candidate["bbox_xyxy"], old["bbox_xyxy"]) > threshold
            for old in selected
        ):
            continue
        selected.append(candidate)
    return selected
