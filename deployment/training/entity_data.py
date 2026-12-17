import argparse
import hashlib
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).absolute().parents[2]
sys.path.insert(0, str(ROOT / "deployment/benchmarks"))
from entity_plan import ENTITY_SYSTEM  # noqa: E402

OBJECTS = {
    "train": [
        "red cup",
        "blue cup",
        "green bowl",
        "black bowl",
        "white mug",
        "yellow and white mug",
        "red and blue cup",
        "black and white bowl",
        "milk",
        "cream cheese",
        "butter",
        "alphabet soup",
        "tomato sauce",
        "moka pot",
        "book",
        "orange juice",
        "chocolate pudding",
        "wine bottle",
    ],
    "validation": [
        "purple bowl",
        "orange cup",
        "green and white mug",
        "black bottle",
        "rice bag",
        "spoon",
    ],
    "test": [
        "cyan and white mug",
        "yellow and blue cup",
        "silver bowl",
        "wooden block",
        "tea packet",
        "measuring jug",
        "red cube",
        "round nut",
        "milk carton",
        "frame",
        "tool",
    ],
}
TEMPLATES = {
    "train": [
        ("move", "Move the {a} to the {d}.", 1),
        ("pick", "Pick up the {a} and put it on the {d}.", 1),
        ("lift", "Lift the {a}.", 1),
        ("pair", "Put both the {a} and the {b} into the {d}.", 2),
        ("place", "Place the {a} beside the {r}.", 1),
        ("spatial", "Pick the {a} next to the {r} and place it in the {d}.", 1),
        ("open_put", "Open the drawer, then put the {a} inside.", 1),
        ("switch_put", "Turn on the stove and place the {a} on it.", 1),
        ("put_close", "Put the {a} in the drawer, then close it.", 1),
        ("retrieve", "Take the {a} out of the drawer.", 1),
        ("negative_reference", "Move the {a} and keep the {r} where it is.", 1),
        ("contact", "Open the {c}.", 0),
        ("contact_close", "Close the {c}.", 0),
        ("switch", "Turn the stove on.", 0),
    ],
    "validation": [
        ("relocate", "Relocate the {a} onto the {d}.", 1),
        ("pair_relocate", "Transfer the {a} and the {b} into the {d}.", 2),
        ("contact_release", "Pull the {c} open.", 0),
        ("reference", "Use the {r} as a landmark; carry the {a} to the {d}.", 1),
    ],
    "test": [
        ("gripper_relocate", "Using the gripper, relocate the {a} from the table to the {d}.", 1),
        (
            "separate_pair",
            "First transfer the {a} to the {d}; afterwards transfer the {b} there too.",
            2,
        ),
        (
            "leave_reference",
            "Leave the {r} untouched. The only item to carry to the {d} is the {a}.",
            1,
        ),
        ("stove_then_carry", "Switch the stove on. Afterwards carry the {a} to it.", 1),
        ("contact_only", "Only operate the {c}: close it without carrying any loose object.", 0),
        ("inside_retrieve", "Retrieve the {a} from inside the cabinet and set it on the {d}.", 1),
        ("stack", "Stack the {a} on the {r}.", 1),
        ("both_then_close", "Load the {a} plus the {b} into the drawer and shut it.", 2),
    ],
}
DESTINATIONS = ["basket", "tray", "plate", "shelf", "bin"]
REFERENCES = ["ramekin", "plate", "jar", "marker"]
CONTACTS = ["drawer", "door", "cabinet"]


def canonical(name):
    return name.removesuffix(" box").replace(" ", "_")


def generate(split, count):
    rng = random.Random(20261204 + list(OBJECTS).index(split))
    result = []
    seen = set()
    templates = TEMPLATES[split]
    for index in range(count):
        kind, template, moved = templates[index % len(templates)]
        for _ in range(1000):
            a, b = rng.sample(OBJECTS[split], 2)
            values = dict(
                a=a,
                b=b,
                d=rng.choice(DESTINATIONS),
                r=rng.choice(REFERENCES),
                c=rng.choice(CONTACTS),
            )
            instruction = template.format(**values)
            if instruction not in seen:
                break
            if moved == 0:
                instruction = instruction.rstrip(".") + " Leave every loose object in place."
                if instruction not in seen:
                    break
        else:
            continue
        seen.add(instruction)
        targets = [canonical(v) for v in [a, b][:moved]]
        group = (
            split
            + "/"
            + kind
            + "/"
            + hashlib.sha256(json.dumps(sorted(targets)).encode()).hexdigest()[:16]
        )
        result.append(
            dict(
                sample_id=f"{split}_{len(result):04d}",
                split=split,
                group_id=group,
                template_id=kind,
                instruction=instruction,
                targets=targets,
                messages=[
                    dict(role="system", content=ENTITY_SYSTEM),
                    dict(role="user", content=instruction),
                    dict(
                        role="assistant",
                        content=json.dumps(dict(targets=targets), separators=(",", ":")),
                    ),
                ],
                label_source="deterministic template roles; moved placeholders only",
            )
        )
    return result


def request(row):
    return dict(
        packet_id=row["sample_id"],
        condition="targets_only",
        body=dict(
            messages=[
                dict(role=m["role"], content=m["content"])
                for m in row["messages"]
                if m["role"] != "assistant"
            ],
            max_tokens=96,
        ),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    splits = {
        name: generate(name, count)
        for name, count in (("train", 840), ("validation", 64), ("test", 128))
    }
    for first in splits:
        for second in splits:
            if first == second:
                continue
            if {r["instruction"] for r in splits[first]} & {
                r["instruction"] for r in splits[second]
            }:
                raise ValueError("Cross-split identical input")
            if set(OBJECTS[first]) & set(OBJECTS[second]):
                raise ValueError("Cross-split object phrase")
    for name, rows in splits.items():
        if name != "test":
            with (args.out / (name + ".jsonl")).open("x", encoding="utf-8") as handle:
                for row in rows:
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        jobs = [request(r) for r in rows]
        if name != "train":
            write(
                args.out / (name + "_plan.json"),
                dict(
                    schema="rua.entities.package10.v1",
                    jobs=jobs,
                    conditions=["targets_only"],
                    packet_ids=[j["packet_id"] for j in jobs],
                    temperature=0,
                    scope="Synthetic instruction entity extraction, not robot task success",
                ),
            )
        if name == "test":
            with (args.out / "test_inputs.jsonl").open("x", encoding="utf-8") as handle:
                for job in jobs:
                    handle.write(json.dumps(job) + "\n")
        write(
            args.out / (name + "_scoring.json"),
            [
                dict(
                    sample_id=r["sample_id"],
                    packet_id=r["sample_id"],
                    targets=r["targets"],
                    group_id=r["group_id"],
                    template_id=r["template_id"],
                    split=name,
                )
                for r in rows
            ],
        )
    plan = dict(
        schema="rua.entities.sft.data.v1",
        seed=20261204,
        counts={k: len(v) for k, v in splits.items()},
        objects=OBJECTS,
        templates=TEMPLATES,
        source="deterministic generated supervision",
        test_labels_in_training=False,
        model_outputs_seen=False,
        model_system_sha256=hashlib.sha256(ENTITY_SYSTEM.encode()).hexdigest(),
        fixed_training=dict(
            max_steps=100,
            lr=1e-4,
            batch_size=1,
            gradient_accumulation_steps=4,
            max_seq_length=256,
            rank=8,
            alpha=16,
            dropout=0,
            seed=20261204,
        ),
        split_policy=(
            "Disjoint template families and moved-object phrases; "
            "same combinations stay within split"
        ),
        evaluation_scope="Synthetic composition plus separately frozen benchmark instructions",
        original_benchmark32="Historical regression, already inspected; not fresh test",
        files={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in args.out.iterdir()},
    )
    write(args.out / "plan.json", plan)
    print(json.dumps(dict(counts=plan["counts"], files=list(plan["files"]))))


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
