import argparse
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    plan = json.loads((args.preflight / "plan.json").read_text())
    gallery = Image.new("RGB", (1600, math.ceil(len(plan["tasks"]) / 5) * 380), "#15202b")
    draw = ImageDraw.Draw(gallery)
    for index, case in enumerate(plan["tasks"]):
        x, y = (index % 5) * 320, (index // 5) * 380
        source = args.preflight / f"{case['case_id']}_s{case['seeds'][0]}"
        frame = source / f"inputs/{case['case_id']}_agentview_f000000.png"
        if frame.exists():
            gallery.paste(Image.open(frame).resize((312, 312)), (x + 4, y + 4))
        draw.text((x + 8, y + 324), case["case_id"], fill="white")
        draw.text((x + 8, y + 344), case["skill"], fill="#9fe0be")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    gallery.save(args.out)


if __name__ == "__main__":
    main()
