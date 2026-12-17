import argparse
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

from prepare import supervised_answer

sys.path.insert(0, str(Path(__file__).absolute().parents[1] / "perception"))
from dataset import read_jsonl, validate_groups, write_json, write_jsonl  # noqa: E402
from predict import build_prompt  # noqa: E402


def candidates(source):
    result = []
    for sample in read_jsonl(source / "manifest.jsonl"):
        answer = supervised_answer(source, sample)
        if answer is None:
            continue
        result.append(
            dict(
                sample_id=sample["sample_id"],
                split=sample["split"],
                split_group=sample["split_group"],
                input=sample["input"],
                annotation=sample["annotation"],
                image=str((source / sample["input"]["image"]).absolute()),
                pixel_sha256=sample["input"]["pixel_sha256"],
                target_id=sample["input"]["target_id"],
                query=sample["input"]["query"],
                prompt=build_prompt(sample["input"]),
                answer=answer,
                source=str(source.absolute()),
                variant=sample.get("variant", "original"),
            )
        )
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--train-source", type=Path, required=True)
    parser.add_argument("--validation-source", type=Path, required=True)
    parser.add_argument("--test-source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--message-order", choices=("text_image", "image_text"), default="text_image"
    )
    parser.add_argument("--image-side", type=int, default=256)
    parser.add_argument("--processor-max-pixels", type=int, default=589824)
    args = parser.parse_args()
    pools = defaultdict(list)
    for row in candidates(args.train_source):
        if row["split"] == "train":
            pools[row["answer"]["visibility"]].append(row)
    randomizer = random.Random(20261204)
    quotas = {"visible": 96, "unknown": 16, "absent": 16}
    selected = []
    for visibility, quota in quotas.items():
        pool = sorted(pools[visibility], key=lambda r: r["sample_id"])
        randomizer.shuffle(pool)
        if len(pool) < quota:
            raise ValueError("Insufficient visibility class")
        groups = defaultdict(list)
        for row in pool:
            groups[row["target_id"]].append(row)
        while quota:
            for key in sorted(groups):
                if groups[key] and quota:
                    selected.append(groups[key].pop())
                    quota -= 1
    validation = [r for r in candidates(args.validation_source) if r["split"] == "validation"]
    test = [r for r in candidates(args.test_source) if r["split"] == "test"]
    if {r["split"] for r in validation} != {"validation"} or {r["split"] for r in test} != {"test"}:
        raise ValueError("Fresh tasks must retain preassigned family split")
    all_rows = selected + validation + test
    for row in all_rows:
        if (row["input"]["width"], row["input"]["height"]) != (args.image_side, args.image_side):
            raise ValueError("All input images must match the proposed image side")
        row["message_order"] = args.message_order
    validate_groups(all_rows)
    if set(r["split_group"] for r in selected) & set(r["split_group"] for r in validation + test):
        raise ValueError("Fresh evaluation family leaked")
    args.out.mkdir(parents=True, exist_ok=False)
    for split, rows in (("train", selected), ("validation", validation), ("test", test)):
        write_jsonl(args.out / (split + ".jsonl"), rows)
    config = dict(
        schema="rua.locator.pilot.r2.proposal",
        state="prepared_not_executed",
        seed=20261204,
        optimizer_steps=64,
        gradient_accumulation=2,
        learning_rate=0.0001,
        image_side=args.image_side,
        image_min_pixels=65536,
        image_max_pixels=args.processor_max_pixels,
        message_order=args.message_order,
        lora_rank=8,
        lora_alpha=16,
        train_visibility_quotas=quotas,
        train=len(selected),
        validation=len(validation),
        test=len(test),
        sources=[
            str(s.absolute()) for s in (args.train_source, args.validation_source, args.test_source)
        ],
        per_split_visibility={
            split: dict(Counter(r["answer"]["visibility"] for r in rows))
            for split, rows in (("train", selected), ("validation", validation), ("test", test))
        },
        experiment_changes=[
            "75% visible / 12.5% unknown / 12.5% absent; compare refusal collapse",
            "new goal/spatial task families; r1 held-out families are now development history",
            "validation loss must cover every class and all validation examples",
            "same image resolution/order/template before and after; calibrate raw output first",
            "score selective accuracy together with coverage and visible false-unknown rate",
            "do not promise coordinate-weighted loss until supervised token spans are unit-tested",
        ],
        gpu_scheduled=False,
        training_started=False,
        execution_ready=False,
        remaining_gates=[
            "B resource handoff; no GPU scheduled",
            "layout frozen from B diagnostic, runtime processor/token budget still needs preflight",
            "full-class validation loss implemented and audited before training",
            "prepared rows are not a directly staged training payload",
        ],
        deployment_ready=False,
        stop_rule="If visible coverage collapses, mark failed, do not silently retune on test",
    )
    write_json(args.out / "plan.json", config)
    print(json.dumps(config, indent=2))


if __name__ == "__main__":
    main()
