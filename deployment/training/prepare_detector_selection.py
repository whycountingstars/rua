import hashlib
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).absolute().parents[2]
OUT = ROOT / "runs/A_parent_selection_20261209_v1"


def main():
    OUT.mkdir(exist_ok=False)
    source = ROOT / "runs/B_part_expanded_20261209_v1/manifest.json"
    manifest = json.loads(source.read_bytes())
    selected = [
        row
        for row in manifest["images"]
        if int(hashlib.sha256(str(row["image_id"]).encode()).hexdigest()[:8], 16) % 10 == 0
    ]
    inputs = OUT / "inputs"
    inputs.mkdir()
    rows = []
    for row in selected:
        rgb = Image.open(source.parent / row["file"]).convert("RGB")
        assert hashlib.sha256(rgb.tobytes()).hexdigest() == row["pixel_sha256"]
        path = inputs / f"{row['image_id']}.png"
        rgb.save(path)
        rows.append(
            dict(
                image_id=row["image_id"],
                file=path.name,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                pixel_sha256=row["pixel_sha256"],
            )
        )
    (inputs / "inputs.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
    )
    (OUT / "manifest.json").write_text(
        json.dumps({**manifest, "images": selected}, indent=2), encoding="utf-8"
    )
    plan = dict(
        source_manifest_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        images=len(rows),
        source_split="train/internal_selection",
        test_images_used=False,
        selector="fixed SHA(image_id) % 10 == 0",
    )
    (OUT / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    print(json.dumps(plan))


if __name__ == "__main__":
    main()
