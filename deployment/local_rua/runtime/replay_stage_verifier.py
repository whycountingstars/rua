import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).absolute().parents[3]
sys.path.insert(0, str(ROOT / "deployment/local_rua/evaluation"))
from model_wait_ledger import ModelWaitLedger  # noqa: E402
from planner_client import PlannerClient  # noqa: E402

CASES = [
    (1, "alphabet soup can", "red and green can with alphabet soup label", "fail"),
    (2, "alphabet soup can", "red and green can with alphabet soup label", "pass"),
    (3, "cream cheese box", "small blue cheese box", "fail"),
    (4, "cream cheese box", "small blue cheese box", "pass"),
]


def goal_text(target, appearance):
    goal = dict(
        target=target,
        appearance=appearance,
        relation="inside",
        reference="basket",
        reference_appearance="brown woven basket",
        completion_cue="target released and settled",
        assertion=f"The {appearance} is released and settled inside the brown woven basket.",
    )
    return (
        "Structured acceptance goal: "
        + json.dumps(goal, ensure_ascii=False)
        + "\nCheck whether this desired state is actually visible: "
        + goal["assertion"]
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--endpoint", default="http://127.0.0.1:18831/v1")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    ledger = ModelWaitLedger(args.out / "model_wait.jsonl", episode_id=args.out.name)
    client = PlannerClient(
        args.out / "requests",
        ledger,
        base_url=args.endpoint,
        model="DAGroup-PKU/PyRUA-Lean-Coder-v0.1-4B",
        timeout_s=50,
    )
    rows = []
    for frame, target, appearance, expected in CASES:
        path = ROOT / f"runs/A_stage_demo_20261208_v1/normal/keyframe_{frame:02d}.png"
        with Image.open(path) as image:
            views = [np.array(image.crop((x, 48, x + 256, 304))) for x in (0, 256)]
        try:
            response = client.ask(
                "You are an independent visual checker. The acceptance goal is desired state, "
                "not evidence that it happened. Inspect both images as simultaneous views. "
                "PASS only if visible evidence shows the same target and appearance satisfies "
                "the relation and is released. FAIL only if clearly visible and false. "
                "UNKNOWN if identity or relation cannot be established. Never assume the goal "
                "is true. Reply exactly PASS, FAIL, or UNKNOWN. No explanation.",
                goal_text(target, appearance),
                views,
                component="vision",
                max_tokens=8,
            )
            status = response.get("status", "invalid")
            row = dict(frame=frame, target=target, expected=expected, predicted=status)
        except Exception as exc:
            row = dict(
                frame=frame,
                target=target,
                expected=expected,
                predicted="error",
                error_type=type(exc).__name__,
            )
        rows.append(row)
        print(json.dumps(row), flush=True)
    report = dict(
        cases=rows,
        matched=sum(r["expected"] == r["predicted"] for r in rows),
        count=len(rows),
        accounting=ledger.summary(),
        scope="Four historical diagnostic stage boundaries; not a held-out benchmark",
    )
    (args.out / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
