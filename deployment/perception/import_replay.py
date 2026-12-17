import argparse
import json
from pathlib import Path

import numpy as np
from dataset import load_dataset, pixel_hash, write_json, write_jsonl
from PIL import Image


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--replay", type=Path, required=True)
    parser.add_argument("--source-image", type=Path, required=True)
    parser.add_argument("--target-id", default="alphabet_soup_1")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root, samples = load_dataset(args.manifest)
    with Image.open(args.source_image) as image:
        source_hash = pixel_hash(np.asarray(image.convert("RGB")))
    matches = [
        s
        for s in samples
        if s["input"]["pixel_sha256"] == source_hash and s["input"]["target_id"] == args.target_id
    ]
    if len(matches) != 1:
        parser.error(f"Expected exactly one identical-image/target match; got {len(matches)}")
    source = json.loads(args.replay.read_text(encoding="utf-8"))
    if not source["prompt"].startswith(f"Locate {args.target_id},"):
        parser.error("Replay prompt does not match target")
    sample = matches[0]
    with Image.open(root / sample["input"]["image"]) as image:
        if pixel_hash(np.asarray(image.convert("RGB"))) != source_hash:
            parser.error("Dataset image hash no longer matches")
    predictions = []
    for record in source["records"]:
        response = record["response"]
        predictions.append(
            dict(
                sample_id=sample["sample_id"],
                pixel_sha256=source_hash,
                selection=response["choices"][0]["message"]["content"],
                latency_s=record["wall_s"],
                usage=response.get("usage"),
                temperature=record["temperature"],
                model=response["model"],
                source_record_index=record["index"],
                source_replay=str(args.replay.absolute()),
            )
        )
    args.out.mkdir(parents=True, exist_ok=False)
    write_jsonl(args.out / "predictions.jsonl", predictions)
    write_json(
        args.out / "provenance.json",
        dict(
            sample_id=sample["sample_id"],
            image_pixel_sha256=source_hash,
            source_image=str(args.source_image.absolute()),
            replay=str(args.replay.absolute()),
            requests_sent=0,
            note="Historical responses scored against identical RGB and new simulator masks",
        ),
    )
    print(json.dumps(dict(sample_id=sample["sample_id"], attempts=len(predictions))))


if __name__ == "__main__":
    main()
