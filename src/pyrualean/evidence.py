# Copyright 2026 PyRUA-Lean Contributors.
# SPDX-License-Identifier: Apache-2.0
"""Read-only evidence shared by the planner's local delegations."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
import math
import re
from typing import Any


class EvidenceBook:
    def __init__(self, guides: Path | None = None) -> None:
        self.guides = guides
        self.segments: dict[tuple[Any, ...], Any] = {}
        self.samples: dict[tuple[Any, ...], dict[str, Any]] = {}
        self.excerpts: list[dict[str, Any]] = []
        self._lines: list[tuple[str, int, str]] | None = None

    def record(self, key: tuple[Any, ...], result: Any) -> dict[str, Any]:
        sample_id = self.samples.get(key, {}).get("sample_id", f"s{len(self.samples) + 1}")
        self.samples[key] = {
            "sample_id": sample_id,
            "query": key[0] or f"point {key[1]}",
            "camera": result.camera,
            "step": result.step,
            "found": result.found,
            "surface_xyz": list(result.world_xyz) if result.world_xyz else None,
            "box_xyxy": result.box,
            "pixel_rows": result.pixel_rows,
            "pixel_cols": result.pixel_cols,
        }
        return self.samples[key]

    def recent(self) -> list[dict[str, Any]]:
        return list(self.samples.values())[-4:]

    def search(self, query: str) -> list[dict[str, Any]]:
        """Return short cited passages from the supplied operating guides."""
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Provide a nonempty guide query.")
        if self._lines is None:
            self._lines = []
            if self.guides and self.guides.is_dir():
                for path in sorted(self.guides.glob("*.md")):
                    self._lines.extend((path.name, i, line) for i, line in
                                       enumerate(path.read_text().splitlines(), 1))
        words = set(re.findall(r"\w+", query.casefold()))
        documents = [set(re.findall(r"\w+", text.casefold())) for _, _, text in self._lines]
        frequency = Counter(word for document in documents for word in document)
        weights = {word: math.log((len(documents) + 1) / (frequency[word] + 1))
                   for word in words}
        ranked = sorted(range(len(documents)), key=lambda i:
                        sum(weights[word] for word in words & documents[i]), reverse=True)
        chosen: list[dict[str, Any]] = []
        for index in ranked:
            if not words & documents[index]:
                continue
            name, line, _ = self._lines[index]
            if any(x["source"] == name and x["start_line"] <= line <= x["end_line"]
                   for x in chosen):
                continue
            neighbors = [(number, text) for source, number, text in
                         self._lines[max(0, index - 3):index + 4] if source == name]
            headings = []
            in_code = False
            for source, number, text in self._lines:
                if source != name or number > line:
                    continue
                if text.startswith(("\x60\x60\x60", "~~~")):
                    in_code = not in_code
                if not in_code and re.match(r"^#{1,6}\s+", text):
                    depth = len(text) - len(text.lstrip("#"))
                    headings = headings[:depth - 1] + [text.lstrip("# ").strip()]
            excerpt = {"source": name, "section": headings, "start_line": neighbors[0][0],
                       "end_line": neighbors[-1][0],
                       "text": "\n".join(text for _, text in neighbors)[:1200]}
            chosen.append(excerpt)
            if len(chosen) == 4:
                break
        # Preserve cited results from earlier queries in this delegation, with a
        # bounded recent set. The caller clears this set for each new delegation.
        recent = {(x["source"], x["start_line"], x["end_line"]): x for x in self.excerpts}
        for excerpt in chosen:
            key = (excerpt["source"], excerpt["start_line"], excerpt["end_line"])
            recent.pop(key, None)
            recent[key] = excerpt
        self.excerpts = list(recent.values())[-8:]
        return chosen


def overlapping_samples(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Expose descriptions that resolved to almost the same recorded image region."""
    samples = [(row["query"], row["camera"], frame)
               for row in rows for label in ("current", "before")
               if (frame := row.get(label)) and frame.get("box") is not None]
    overlaps = []
    for index, (query, camera, left) in enumerate(samples):
        for other_query, other_camera, right in samples[index + 1:]:
            if query == other_query or camera != other_camera or left["step"] != right["step"]:
                continue
            a, b = left["box"], right["box"]
            intersection = max(0, min(a[2], b[2])-max(a[0], b[0])) * max(0, min(a[3], b[3])-max(a[1], b[1]))
            union = max(0, a[2]-a[0])*max(0, a[3]-a[1]) + max(0, b[2]-b[0])*max(0, b[3]-b[1]) - intersection
            if union > 0 and intersection/union >= 0.95:
                overlaps.append({"sample_ids":[left["sample_id"],right["sample_id"]],
                                 "fact":"Different descriptions resolve to the same image region."})
    return overlaps


def measurement_preview(png: bytes, samples: list[dict[str, Any]]) -> bytes:
    """Draw measured boxes without changing the source pixel coordinate system."""
    import io
    from PIL import Image, ImageDraw

    view = Image.open(io.BytesIO(png)).convert("RGB")
    draw = ImageDraw.Draw(view)
    for index, sample in enumerate(samples):
        box = sample.get("box")
        if box is None:
            continue
        x0,y0,x1,y1 = map(float, box)
        if not all(math.isfinite(v) for v in (x0,y0,x1,y1)) or x1 <= x0 or y1 <= y0:
            continue
        color = "#00ff80" if sample.get("found") else "#ffb000"
        draw.rectangle((x0,y0,x1,y1), outline=color, width=3)
        draw.text((max(0,x0), max(0,y0-12*(index+1))), sample["sample_id"],
                  fill=color, stroke_width=1, stroke_fill="black")
    out=io.BytesIO();view.save(out,format="PNG")
    return out.getvalue()


def _plane_statistics(points: Any) -> dict[str, Any]:
    """Fit observed samples; residuals do not establish semantic surface identity."""
    import numpy as np
    if len(points) < 3:
        return {"unavailable": "At least three non-collinear samples are required."}
    center = points.mean(axis=0)
    _, singular, axes = np.linalg.svd(points - center, full_matrices=False)
    if singular[1] <= np.finfo(float).eps * max(points.shape) * singular[0]:
        return {"unavailable": "Selected samples have insufficient spatial spread."}
    normal = axes[-1]
    if normal[np.argmax(np.abs(normal))] < 0:
        normal = -normal
    offset = -float(normal @ center)
    residual = points @ normal + offset
    return {"equation": "normal_xyz dot [x,y,z] + offset_m = 0",
            "normal_xyz": normal.round(6).tolist(), "offset_m": round(offset, 6),
            "centroid_xyz_m": center.round(6).tolist(),
            "rmse_m": round(float(np.sqrt(np.mean(residual ** 2))), 6),
            "p95_abs_residual_m": round(float(np.percentile(np.abs(residual), 95)), 6),
            "meaning": "Least-squares plane of selected visible samples; mixed surfaces can fit poorly. No object identity, contact point or safe-action claim."}


def _apply_filters(valid: Any, window: Any, colors: Any, filters: dict[str, Any]) -> Any:
    """Apply already validated filters identically for statistics and pixel witnesses."""
    valid = valid.copy()
    if "z_range" in filters:
        low, high = filters["z_range"]
        if low is not None:
            valid &= window[..., 2] >= low
        if high is not None:
            valid &= window[..., 2] <= high
    if "rgb_min" in filters or "rgb_max" in filters:
        low = filters.get("rgb_min", [0, 0, 0]); high = filters.get("rgb_max", [255, 255, 255])
        valid &= ((colors >= low) & (colors <= high)).all(axis=2)
    return valid


def region_statistics(world: Any, rows: list[int], cols: list[int], eef: Any, *,
                      rgb: Any = None, filters: dict[str, Any] | None = None,
                      fit_plane: bool = False, mask: Any = None) -> dict[str, Any]:
    """Compute selected visible-surface statistics, optionally inside an aligned mask."""
    import numpy as np
    world = np.asarray(world)
    eef = np.asarray(eef, dtype=np.float64)
    if eef.shape != (3,) or not np.isfinite(eef).all():
        raise ValueError("Expected a finite recorded EEF world position.")
    if world.ndim != 3 or world.shape[2] != 3:
        raise ValueError("Expected a high-resolution H x W x3 world map.")
    for bounds in (rows, cols):
        if not isinstance(bounds, (list, tuple)) or len(bounds) != 2 or any(type(v) is not int for v in bounds) or bounds[0] >= bounds[1]:
            raise ValueError("rows and cols must be integer [start,end) ranges.")
    if type(fit_plane) is not bool:
        raise ValueError("fit_plane must be a boolean.")
    if filters is None:
        filters = {}
    if not isinstance(filters, dict) or set(filters) - {"z_range", "rgb_min", "rgb_max"}:
        raise ValueError("filters permits z_range, rgb_min and rgb_max only.")
    r0, r1 = (max(0, min(world.shape[0], v)) for v in rows)
    c0, c1 = (max(0, min(world.shape[1], v)) for v in cols)
    if r0 >= r1 or c0 >= c1:
        raise ValueError("Requested region does not intersect the image.")
    window = world[r0:r1, c0:c1].astype(np.float64, copy=False)
    valid = np.isfinite(window).all(axis=2) & np.any(window != 0, axis=2)
    if mask is not None:
        mask = np.asarray(mask)
        if mask.shape != world.shape[:2] or mask.dtype != np.bool_:
            raise ValueError("Selection mask must be boolean and match the world map camera/frame dimensions.")
        valid &= mask[r0:r1, c0:c1]
    initial_valid = int(valid.sum())
    unfiltered_points = window[valid] if filters else None
    unfiltered_pixels = np.argwhere(valid) if filters else None
    z_range = filters.get("z_range")
    if "z_range" in filters:
        if (not isinstance(z_range, (list, tuple)) or len(z_range) != 2
                or any(v is not None and (type(v) not in (int, float) or not math.isfinite(v)) for v in z_range)
                or (None not in z_range and z_range[0] >= z_range[1])):
            raise ValueError("z_range requires ordered [minimum,maximum] world metres; null means an open bound.")
    colors = None
    if "rgb_min" in filters or "rgb_max" in filters:
        rgb = np.asarray(rgb)
        if rgb.shape != world.shape:
            raise ValueError("RGB must match the world map camera, frame and dimensions.")
        low = filters.get("rgb_min", [0, 0, 0]); high = filters.get("rgb_max", [255, 255, 255])
        for bound in (low, high):
            if not isinstance(bound, (list, tuple)) or len(bound) != 3 or any(type(v) not in (int, float) or not math.isfinite(v) or not 0 <= v <= 255 for v in bound):
                raise ValueError("RGB bounds must have three finite values in0..255.")
        if any(a > b for a, b in zip(low, high)):
            raise ValueError("RGB minimum must not exceed maximum.")
        colors = rgb[r0:r1, c0:c1]
    valid = _apply_filters(valid, window, colors, filters)
    points = window[valid].astype(np.float64)
    if not len(points):
        raise ValueError("No valid depth samples survive the requested selection.")
    q = np.percentile(points, [5, 50, 95], axis=0)
    indices = np.argwhere(valid); peak = int(np.argmax(points[:, 2])); lowest = int(np.argmin(points[:, 2]))
    result = {"pixel_rows": [r0, r1], "pixel_cols": [c0, c1],
              "clipped": list(rows) != [r0, r1] or list(cols) != [c0, c1],
              "valid_pixels": len(points), "region_pixels": int(valid.size),
              "axis_quantiles_xyz_m": {"p05": q[0].round(4).tolist(), "p50": q[1].round(4).tolist(), "p95": q[2].round(4).tolist()},
              "axis_min_max_xyz_m": [points.min(axis=0).round(4).tolist(), points.max(axis=0).round(4).tolist()],
              "surface_median_minus_eef_xyz_m": (q[1] - eef).round(4).tolist(),
              "max_z_sample": {"pixel_rc": (indices[peak] + [r0, c0]).tolist(), "xyz_m": points[peak].round(4).tolist()},
              "min_z_sample": {"pixel_rc": (indices[lowest] + [r0, c0]).tolist(), "xyz_m": points[lowest].round(4).tolist()},
              "selection_kind": "segmentation_mask" if mask is not None else "rectangle",
              "meaning": "Visible samples in the selected mask/region, which can select the wrong instance or contain occluders. Axis quantiles are not an object centre, full dimensions, a contact pose, an interior floor or holding proof."}
    if filters:
        unfiltered_peak = int(np.argmax(unfiltered_points[:, 2]))
        result.update(unfiltered_axis_min_max_xyz_m=[unfiltered_points.min(axis=0).round(4).tolist(), unfiltered_points.max(axis=0).round(4).tolist()],
                      unfiltered_max_z_sample={"pixel_rc": (unfiltered_pixels[unfiltered_peak] + [r0, c0]).tolist(), "xyz_m": unfiltered_points[unfiltered_peak].round(4).tolist()})
        result.update(selection=dict(filters), valid_pixels_before_filter=initial_valid,
                      selected_pixel_rows=[int(indices[:, 0].min()) + r0, int(indices[:, 0].max()) + r0 + 1],
                      selected_pixel_cols=[int(indices[:, 1].min()) + c0, int(indices[:, 1].max()) + c0 + 1])
    if fit_plane:
        result["plane_fit"] = _plane_statistics(points)
    return result
