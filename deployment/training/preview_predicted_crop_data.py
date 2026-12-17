import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).absolute().parents[2]
OUT = ROOT / "runs/A_part_predicted_crops_20261209_v1"
data = np.load(OUT / "selection.npz")
canvas = Image.new("RGB", (256 * 3, 288 * 4), "white")
draw = ImageDraw.Draw(canvas)
chosen = []
for category, name in enumerate(("screen", "handle", "cap")):
    for label in (1, 0):
        indices = np.flatnonzero((data["categories"] == category) & (data["present"] == label))[:2]
        for offset, index in enumerate(indices):
            rgb = data["rgb"][index].copy()
            if label:
                mask = data["masks"][index] > 127
                rgb[mask] = ((rgb[mask].astype(float) + np.array([255, 0, 0])) / 2).astype("uint8")
            row = (1 - label) * 2 + offset
            canvas.paste(Image.fromarray(rgb), (category * 256, row * 288 + 30))
            draw.text(
                (category * 256 + 5, row * 288 + 5),
                f"{name}: {'matched' if label else 'rejected proposal'} #{index}",
                fill="black",
            )
            chosen.append(dict(index=int(index), category=name, label=label))
canvas.save(OUT / "selection_examples.png")
(OUT / "selection_examples.json").write_text(json.dumps(chosen, indent=2), encoding="utf-8")
print("SAVED_12_SELECTION_CROP_EXAMPLES")
