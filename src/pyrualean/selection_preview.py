"""RGB witnesses for the exact recorded pixels used in numerical evidence."""
from __future__ import annotations

import io
import math
from typing import Any

from .evidence import _apply_filters


def selection_pixels(rgb: Any, world: Any, record: dict[str, Any], mask: Any = None) -> tuple[Any, Any]:
    """Return the original ROI and its actual selected-pixel mask, never a semantic verdict."""
    import numpy as np
    rgb = np.asarray(rgb); world = np.asarray(world)
    if rgb.shape != world.shape or world.ndim != 3 or world.shape[-1] != 3:
        raise ValueError("RGB and world map must share the recorded camera/frame dimensions")
    r0, r1 = record["pixel_rows"]; c0, c1 = record["pixel_cols"]
    if not (0 <= r0 < r1 <= world.shape[0] and 0 <= c0 < c1 <= world.shape[1]):
        raise ValueError("Recorded ROI bounds must lie inside the image")
    window = world[r0:r1, c0:c1]; crop = rgb[r0:r1, c0:c1]
    valid = np.isfinite(window).all(axis=2) & np.any(window != 0, axis=2)
    if mask is not None:
        mask = np.asarray(mask)
        if mask.dtype != np.bool_ or mask.shape != world.shape[:2]:
            raise ValueError("Selection mask must align with this recorded image")
        valid &= mask[r0:r1, c0:c1]
    valid = _apply_filters(valid, window, crop, record.get("selection", {}))
    if int(valid.sum()) != record["valid_pixels"]:
        raise ValueError("Preview selection count differs from numerical evidence")
    return crop, valid


def evidence_montage(records: list[dict[str, Any]], load: Any) -> bytes:
    """Show up to six source-tagged RGB/selected-pixel pairs in one bounded image."""
    import numpy as np
    from PIL import Image, ImageDraw
    if not records:
        raise ValueError("No numerical evidence to preview")
    chosen = records[:6]; width, height = 400, 250
    canvas = Image.new("RGB", (width * min(2, len(chosen)), height * math.ceil(len(chosen) / 2)), "white")
    draw = ImageDraw.Draw(canvas)
    for index, row in enumerate(chosen):
        rgb, world, mask = load(row)
        crop, valid = selection_pixels(rgb, world, row, mask)
        selected = crop.copy(); selected[~valid] = [150, 150, 150]
        r0, r1 = row["pixel_rows"]; c0, c1 = row["pixel_cols"]
        pad_r = max((r1-r0)//2, rgb.shape[0]//8); pad_c = max((c1-c0)//2, rgb.shape[1]//8)
        vr0, vr1 = max(0,r0-pad_r), min(rgb.shape[0],r1+pad_r)
        vc0, vc1 = max(0,c0-pad_c), min(rgb.shape[1],c1+pad_c)
        context = Image.fromarray(np.asarray(rgb[vr0:vr1,vc0:vc1],dtype=np.uint8)).copy()
        ImageDraw.Draw(context).rectangle((c0-vc0,r0-vr0,c1-vc0-1,r1-vr0-1),outline=(255,140,0),width=1)
        x = index % 2 * width; y = index // 2 * height
        name = row.get("source_sample_id", row["sample_id"])
        draw.text((x + 5, y + 5), f"E{index + 1} {name[:40]} | {row['camera']} step {row['step']}", fill="black")
        draw.text((x + 5, y + 21), f"{row['valid_pixels']} selected pixels; ROI identity unverified", fill="black")
        for col, (label, pixels) in enumerate((("Context + ROI outline", context), ("Actual selected pixels", selected))):
            image = pixels.copy() if isinstance(pixels, Image.Image) else Image.fromarray(np.asarray(pixels, dtype=np.uint8))
            image.thumbnail((192, 190), Image.Resampling.NEAREST)
            if max(image.size) < 192:
                scale = min(192 / image.width, 190 / image.height)
                image = image.resize((max(1, int(image.width * scale)), max(1, int(image.height * scale))), Image.Resampling.NEAREST)
            draw.text((x + col * 200 + 5, y + 39), label, fill="black")
            canvas.paste(image, (x + col * 200 + 4, y + 57))
    out = io.BytesIO(); canvas.save(out, format="PNG")
    return out.getvalue()
