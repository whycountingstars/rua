import json
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]


def main():
    plan = json.loads((ROOT / "runs/B2_plan_20261203/plan.json").read_text())
    sources = {
        "coder": ROOT / "runs/B2_coder_context_20261203_r3_final",
        "base": ROOT / "runs/B2_base_paired_20261203",
    }
    rows = {
        name: {
            r["sample_id"]: r
            for r in [
                json.loads(x) for x in (folder / "predictions.jsonl").read_text().splitlines()
            ]
        }
        for name, folder in sources.items()
    }
    out = ROOT / "runs/B2_paired_visuals_20261203"
    out.mkdir(exist_ok=False)
    for index, sample in enumerate(plan["samples"]):
        sid = sample["sample_id"]
        sheet = Image.new("RGB", (1040, 680), "white")
        for column, name in enumerate(["coder", "base"]):
            image = (
                Image.open(Path(plan["dataset"]) / sample["input"]["image"])
                .convert("RGB")
                .resize((512, 512))
            )
            draw = ImageDraw.Draw(image)
            raw = rows[name][sid]["selection"]
            try:
                selection = json.loads(raw)
                box, anchor = selection["bbox_xyxy_norm"], selection["anchor_xy_norm"]
                if box:
                    draw.rectangle([round(v * 512) for v in box], outline="red", width=2)
                if anchor:
                    x, y = [round(v * 511) for v in anchor]
                    draw.ellipse((x - 4, y - 4, x + 4, y + 4), fill="red")
            except (ValueError, TypeError, KeyError):
                pass
            sheet.paste(image, (column * 520, 35))
            canvas = ImageDraw.Draw(sheet)
            canvas.text(
                (column * 520 + 5, 3), name + " " + sample["input"]["target_id"], fill="black"
            )
            lines = [raw[i : i + 75] for i in range(0, min(len(raw), 600), 75)]
            canvas.text((column * 520 + 5, 555), "\n".join(lines), fill="black")
        sheet.save(out / f"pair_{index:02}.png")
    print(out)


if __name__ == "__main__":
    main()
