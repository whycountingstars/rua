import hashlib
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).absolute().parents[2]
SOURCE = ROOT / "runs/B_official_parts_20261209_v1/new_eval_v1"
OUT = ROOT / "runs/A_official_parts_20261209_v1/local/png_inputs"
OUT.mkdir(parents=True, exist_ok=False)
rows, receipt = [], []
for line in (SOURCE / "inputs.jsonl").read_text(encoding="utf-8").splitlines():
    row = json.loads(line)
    path = SOURCE / row["file"]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == row["sha256"]
    with Image.open(path) as image:
        rgb = image.convert("RGB")
    assert hashlib.sha256(rgb.tobytes()).hexdigest() == row["pixel_sha256"]
    target = OUT / f"{row['image_id']}.png"
    rgb.save(target)
    with Image.open(target) as image:
        assert hashlib.sha256(image.convert("RGB").tobytes()).hexdigest() == row["pixel_sha256"]
    png_sha = hashlib.sha256(target.read_bytes()).hexdigest()
    rows.append({**row, "file": target.name, "sha256": png_sha})
    receipt.append(
        {"image_id": row["image_id"], "jpeg_sha256": row["sha256"], "png_sha256": png_sha}
    )
(OUT / "inputs.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
(OUT / "conversion.json").write_text(
    json.dumps(
        {"pixel_sha256_unchanged": True, "images": len(rows), "receipts": receipt}, indent=2
    ),
    encoding="utf-8",
)
print(json.dumps({"png_images": len(rows), "pixels_preserved": True}))
