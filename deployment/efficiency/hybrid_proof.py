import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    canvas = Image.new("RGB", (1080, 780), "white")
    draw = ImageDraw.Draw(canvas)
    evidence = []
    for index, task in enumerate([0, 3]):
        root = args.run / f"hybrid_t{task}_s0"
        result = json.loads((root / "result.json").read_text())
        decisions = [json.loads(s) for s in (root / "decisions.jsonl").read_text().splitlines()]
        handoff = next(d for d in decisions if d["request_vla"])
        initial = ImageOps.mirror(Image.open(root / "initial_vla.png").convert("RGB"))
        final = ImageOps.mirror(Image.open(root / "final_vla.png").convert("RGB"))
        handoff_image = root / "images" / f"{handoff['frame_id']:06}.png"
        middle = Image.open(handoff_image).convert("RGB")
        y = index * 390
        draw.text(
            (10, y + 8),
            f"Task {task}: native_success={result['environment_success']}; agent handoffs=1",
            fill="black",
        )
        for column, (image, title) in enumerate(
            [
                (initial, "Initial scene"),
                (middle, "Perception -> agent -> VLA"),
                (final, "Final scene (native predicate true)"),
            ]
        ):
            x = column * 360
            draw.text((x + 10, y + 30), title, fill="black")
            canvas.paste(image.resize((350, 330)), (x + 5, y + 50))
        evidence.append(
            dict(
                task=task,
                result=str(root / "result.json"),
                frame=handoff["frame_id"],
                event_request_id=handoff["request_id"],
                handoff_source=str(handoff_image),
                policy_images_horizontal_mirror_for_display=True,
                success_source="Recorded native predicate, not a conclusion from these images",
            )
        )
    args.out.mkdir(parents=True, exist_ok=True)
    canvas.save(args.out / "handoff_scenes.png")
    (args.out / "handoff_scenes.json").write_text(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    main()
