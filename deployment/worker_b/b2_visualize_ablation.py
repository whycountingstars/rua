import json
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]


def main():
    plan = json.loads((ROOT / "runs/B2_plan_20261203/plan.json").read_text())
    source = ROOT / "runs/B2_coder_ablation_20261203"
    ablation = [json.loads(x) for x in (source / "predictions.jsonl").read_text().splitlines()]
    coder = [
        json.loads(x)
        for x in (ROOT / "runs/B2_coder_context_20261203_r3_final/predictions.jsonl")
        .read_text()
        .splitlines()
    ]
    conditions = [
        (256, "text_image"),
        (256, "image_text"),
        (1024, "text_image"),
        (1024, "image_text"),
    ]
    out = ROOT / "runs/B2_ablation_visuals_20261203"
    out.mkdir(exist_ok=False)
    for sample in [plan["samples"][0], plan["samples"][2], plan["samples"][4], plan["samples"][7]]:
        sheet = Image.new("RGB", (1400, 880), "white")
        for index, (side, order) in enumerate(conditions):
            pool = coder if (side, order) == (1024, "text_image") else ablation
            row = next(
                r
                for r in pool
                if r["sample_id"] == sample["sample_id"]
                and (
                    (side, order) == (1024, "text_image")
                    or (r["image_side"], r["content_order"]) == (side, order)
                )
            )
            tile = (
                Image.open(Path(plan["dataset"]) / sample["input"]["image"])
                .convert("RGB")
                .resize((340, 340))
            )
            x = index * 350
            sheet.paste(tile, (x, 40))
            draw = ImageDraw.Draw(sheet)
            draw.text((x + 5, 4), f"{side} {order}", fill="black")
            raw = row["selection"]
            lines = []
            for line in raw.splitlines():
                lines.extend([line[i : i + 44] for i in range(0, max(1, len(line)), 44)])
            draw.text((x + 5, 390), "\n".join(lines[:28]), fill="black")
        sheet.save(out / (sample["sample_id"] + ".png"))
    print(out)


if __name__ == "__main__":
    main()
