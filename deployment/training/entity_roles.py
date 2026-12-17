import argparse
import hashlib
import json
import random
from pathlib import Path

from entity_data import ENTITY_SYSTEM, canonical, request, write

POOLS = {
    "train": dict(
        items=[
            "red cube",
            "green cube",
            "wooden block",
            "metal block",
            "book",
            "silver bowl",
            "yellow and white mug",
            "red and blue cup",
        ],
        frames=["frame", "red frame", "metal frame", "green frame", "gold frame"],
        tools=["tool", "blue tool", "small tool", "black tool", "copper tool"],
    ),
    "validation": dict(
        items=["purple cube", "teal block", "orange brick", "purple and white cup"],
        frames=["purple frame", "teal frame"],
        tools=["orange tool", "purple tool"],
    ),
    "test": dict(
        items=[
            "yellow block",
            "blue brick",
            "green cylinder",
            "brown cube",
            "pink and white bowl",
            "orange and blue mug",
        ],
        frames=["rectangular frame", "wooden frame", "white frame"],
        tools=["long tool", "wooden tool", "plastic tool"],
    ),
}
TEMPLATES = {
    "train": {
        "stack": "Stack the {a} on the {b}. Leave the {b} in place.",
        "top": "Put the {a} on top of the {b} without moving the {b}.",
        "assemble": "Assemble the {f} on the stand, then hang the {t} on the {f}.",
        "hang": "Leave the {f} on its stand and hang the {t} from the {f}.",
        "contact_carry": "Switch the stove on. Afterwards carry the {a} to the {d}.",
        "two_stage": "Set the {a} beside the {b}, then carry the {b} to the basket.",
        "reference": "Use the {b} as a support for the {a}; only the {a} should be moved.",
        "contact": "Open the {c}. Leave the {a} where it is.",
    },
    "validation": {
        "stack": "Make a tower with the {a} above the stationary {b}.",
        "top": "Place the {a} onto the {b}; the lower object stays still.",
        "assemble": "First install the {f} on the stand. Next suspend the {t} from it.",
        "hang": "With the {f} already installed, suspend the {t} on it.",
        "contact_carry": "Activate the stove before transporting the {a} to the tray.",
        "two_stage": "Bring the {a} next to the {b}; subsequently put the {b} into the basket.",
        "reference": "The {b} is a fixed base. Transfer the {a} onto that base.",
        "contact": "Operate only the cabinet door; do not relocate the {a}.",
    },
    "test": {
        "stack": "Keep the {b} as the bottom of a stack and add the {a} above it.",
        "top": "The {b} must stay put while you position the {a} over it.",
        "assemble": "Mount the {f} onto the stand and, once mounted, attach the {t} to it.",
        "hang": "The {f} is already mounted. Attach the {t} to it without shifting the {f}.",
        "contact_carry": "After enabling the stove, take the {a} across to the {d}.",
        "two_stage": "Put the {a} alongside the {b}, then relocate the latter to the basket.",
        "reference": "Keep the supporting {b} fixed and rest the {a} on it.",
        "contact": "Please open and shut the {c}, keeping the {a} in its current location.",
    },
}


def make_row(split, index, family, instruction, targets):
    targets = list(dict.fromkeys(canonical(t) for t in targets))
    return dict(
        sample_id=f"p11_{split}_{index:04d}",
        split=split,
        group_id=f"{split}/{family}/" + hashlib.sha256(instruction.encode()).hexdigest()[:16],
        template_id=f"p11_{split}_{family}",
        family=family,
        instruction=instruction,
        targets=targets,
        messages=[
            dict(role="system", content=ENTITY_SYSTEM),
            dict(role="user", content=instruction),
            dict(
                role="assistant", content=json.dumps(dict(targets=targets), separators=(",", ":"))
            ),
        ],
        label_source="Explicit moved roles from authored templates; no model teacher",
    )


def generate(split, count):
    rng = random.Random(1100 + list(POOLS).index(split))
    pool = POOLS[split]
    rows, seen = [], set()
    for index in range(count):
        family = list(TEMPLATES[split])[index % 8]
        for _ in range(10000):
            a, b = rng.sample(pool["items"], 2)
            f, t = rng.choice(pool["frames"]), rng.choice(pool["tools"])
            if family == "contact_carry" and (index // 8) % 2:
                a = t
            values = dict(
                a=a,
                b=b,
                f=f,
                t=t,
                d=rng.choice(["tray", "basket", "shelf", "bin"]),
                c=rng.choice(["drawer", "cabinet", "door", "microwave"]),
            )
            instruction = TEMPLATES[split][family].format(**values)
            if instruction not in seen:
                break
        else:
            raise ValueError(f"Unique role examples exhausted: {split}/{family}")
        seen.add(instruction)
        targets = {"assemble": [f, t], "hang": [t], "two_stage": [a, b], "contact": []}.get(
            family, [a]
        )
        rows.append(make_row(split, index, family, instruction, targets))
    return rows


CHALLENGES = {
    "Lift": [
        ("Get the cube clear of the work surface and hold it there.", ["cube"]),
        ("Without relocating the table, pick the cube up.", ["cube"]),
        ("The cube is resting on the table; lift that cube.", ["cube"]),
        ("Grasp and raise the cube while keeping the table still.", ["cube"]),
    ],
    "Stack": [
        ("Leave the green cube as the base and add the red cube above it.", ["red cube"]),
        ("The red cube belongs on top of the stationary green cube.", ["red cube"]),
        (
            "Make a stack by placing the red cube over the green cube; do not shift the base.",
            ["red cube"],
        ),
        ("Use the green cube as a fixed support for the red cube.", ["red cube"]),
    ],
    "Door": [
        ("Use the handle to pull the door open; leave loose objects alone.", []),
        ("Please swing the door open without carrying anything away.", []),
        ("Operate the door handle until the door opens.", []),
        ("Open the hinged door while the objects on the table stay where they are.", []),
    ],
    "PickPlaceMilk": [
        ("Deposit the milk carton into its designated bin.", ["milk carton"]),
        ("The milk carton should be taken off the table and placed in the bin.", ["milk carton"]),
        ("Keep the bin fixed and transfer the milk carton into it.", ["milk carton"]),
        ("Carry the milk carton to the bin, leaving other items in place.", ["milk carton"]),
    ],
    "NutAssemblyRound": [
        ("Thread the round nut onto the peg that fits it.", ["round nut"]),
        ("Keep the peg fixed while lowering the round nut around it.", ["round nut"]),
        ("The round nut belongs on its matching stationary peg.", ["round nut"]),
        ("Take the round nut from the table and seat it on the matching peg.", ["round nut"]),
    ],
    "ToolHang": [
        (
            "Install the frame on the stand; afterwards attach the tool to the frame.",
            ["frame", "tool"],
        ),
        (
            "First get the frame onto the stand, then suspend the tool from that frame.",
            ["frame", "tool"],
        ),
        ("Leave the already installed frame alone and attach the tool to it.", ["tool"]),
        ("The frame is on the stand already; only the tool needs to be hung from it.", ["tool"]),
    ],
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prior-data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    old = [json.loads(line) for line in (args.prior_data / "train.jsonl").read_text().splitlines()]
    random.Random(20261204).shuffle(old)
    splits = {
        "train": old[:200] + generate("train", 200),
        "validation": generate("validation", 32),
        "test": generate("test", 64),
    }
    challenge = []
    for environment, examples in CHALLENGES.items():
        for instruction, targets in examples:
            row = make_row("challenge", len(challenge), environment, instruction, targets)
            row["environment"] = environment
            row["language_source"] = "Project-authored descriptions; not official benchmark labels"
            challenge.append(row)
    splits["challenge"] = challenge
    inputs = [{r["instruction"] for r in data} for data in splits.values()]
    for index, values in enumerate(inputs):
        assert len(values) == len(list(splits.values())[index])
        assert all(not values.intersection(other) for other in inputs[index + 1 :])
    for split, data in splits.items():
        if split in ["train", "validation"]:
            (args.out / (split + ".jsonl")).write_text(
                "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in data), encoding="utf-8"
            )
        if split != "train":
            jobs = [request(r) for r in data]
            write(
                args.out / (split + "_plan.json"),
                dict(
                    schema="rua.entities.package11.v1",
                    jobs=jobs,
                    temperature=0,
                    scope="Text moved-entity roles only; no visual identity or robot success",
                ),
            )
        write(
            args.out / (split + "_scoring.json"),
            [
                {
                    k: r[k]
                    for k in [
                        "sample_id",
                        "targets",
                        "template_id",
                        "group_id",
                        "split",
                        "family",
                        "environment",
                    ]
                    if k in r
                }
                | {"packet_id": r["sample_id"]}
                for r in data
            ],
        )
    write(
        args.out / "plan.json",
        dict(
            schema="rua.entity.roles.data.v1",
            seed=20261204,
            counts={s: len(data) for s, data in splits.items()},
            old_train_replay=200,
            new_role_train=200,
            test_labels_in_training=False,
            model_outputs_seen=False,
            templates=TEMPLATES,
            role_pools=POOLS,
            split_policy=(
                "Disjoint new template strings and new moved phrases; old replay train only"
            ),
            caveat=(
                "Synthetic language roles, not executable robot demonstrations; "
                "challenge related paraphrases"
            ),
            fixed_training=dict(
                max_steps=100,
                lr=5e-5,
                batch_size=1,
                gradient_accumulation_steps=4,
                max_seq_length=256,
                rank=8,
                alpha=16,
                dropout=0,
                seed=20261204,
            ),
            prior_adapter_sha256="e3519804c60bea3b784651b66a1c73111686cd37a9d9b9462a524c5fdfb1bfc5",
            files={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in args.out.iterdir()},
        ),
    )
    print(json.dumps(dict(counts={s: len(data) for s, data in splits.items()})))


if __name__ == "__main__":
    main()
