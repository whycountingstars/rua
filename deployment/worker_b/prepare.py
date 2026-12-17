import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "runs/perception_snapshots_20261203_v3"
PLAN = ROOT / "runs/B_plan_20261203"


def main():
    manifest = DATA / "manifest.jsonl"
    rows = [json.loads(line) for line in manifest.read_text(encoding="utf-8").splitlines()]
    targets = {"alphabet_soup_1", "basket_1", "milk_1", "coffee_mug_1"}
    episodes = {f"libero_object_swap_t{t}_s0" for t in (0, 1, 2)}
    selected = [
        {"sample_id": s["sample_id"], "input": s["input"]}
        for s in rows
        if s["episode_id"] in episodes and s["input"]["target_id"] in targets
    ]
    assert len(selected) == 24
    assert {s["input"]["camera"] for s in selected} == {"agentview", "robot0_eye_in_hand"}
    plan = dict(
        schema="rua.worker_b.plan.v1",
        dataset=str(DATA),
        manifest_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest(),
        selection_method=(
            "Preselected task indices 0,1,2; seed 0 only; both cameras; "
            "alphabet_soup_1,basket_1,milk_1,coffee_mug_1; manifest order. "
            "No annotations read. Dataset collection documents coffee_mug as absent; "
            "actual visibility coverage will be audited after all predictions."
        ),
        temperatures=[0, 1],
        repeats_per_temperature=1,
        max_tokens=192,
        expected_requests=48,
        samples=selected,
        limitations=["3 task indices, 6 images; not 24 independent scenes", "no cherry-picking"],
    )
    PLAN.mkdir(exist_ok=True)
    with (PLAN / "plan.json").open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(plan, indent=2))
    print(
        json.dumps(dict(samples=len(selected), images=len({s["input"]["image"] for s in selected})))
    )


if __name__ == "__main__":
    main()
