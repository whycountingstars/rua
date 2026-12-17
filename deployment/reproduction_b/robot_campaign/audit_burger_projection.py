import argparse
import copy
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace


def read_calls(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    spec = importlib.util.spec_from_file_location(
        "B_burger_validate", args.source / "runtime/validate.py"
    )
    validate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(validate)
    code = (args.source / "frozen_skills/place_burger_fries_d3b046/skills.py").read_text("utf-8")
    rows = []
    for seed in (110001, 110002, 110003):
        sides = {}
        for side in ("original", "projection"):
            path = (
                args.root
                / side
                / "place_burger_fries_d3b046/campaign/evidence"
                / f"F__fallback__reproduction__{seed}__a1"
            )
            episode = json.loads((path / "episode.json").read_bytes())
            calls = read_calls(path / "calls.jsonl") if (path / "calls.jsonl").exists() else []
            observation = next(
                (call["result"] for call in calls if call["method"] == "observe"), None
            )
            located = None
            cache = None
            if observation:
                namespace, _ = validate.load_skills(code)
                located = namespace["locate"](
                    SimpleNamespace(observe=lambda value=observation: copy.deepcopy(value)), {}
                )
                cache = copy.deepcopy(namespace["CACHE"])
            sides[side] = dict(
                episode=episode,
                calls=calls,
                observation=observation,
                original_locate_cpu=located,
                original_cache_cpu=cache,
            )
        a, b = sides["original"], sides["projection"]
        ignored = {"category", "clip_score", "component_index"}

        def geometry(observation, ignored=ignored):
            if not observation:
                return None
            return sorted(
                [
                    {key: value for key, value in item.items() if key not in ignored}
                    for item in observation["roles"].values()
                ],
                key=lambda item: json.dumps(item, sort_keys=True),
            )

        movements = {
            side: [call for call in value["calls"] if call["method"] != "observe"]
            for side, value in sides.items()
        }
        first_instruction, first_step, first_result = None, None, None
        for index, (x, y) in enumerate(
            zip(movements["original"], movements["projection"], strict=False)
        ):
            if first_instruction is None and (x["method"], x["args"]) != (y["method"], y["args"]):
                first_instruction = dict(index=index, original=x, projection=y)
            if first_step is None and x["sim_steps"] != y["sim_steps"]:
                first_step = dict(index=index, original=x, projection=y)
            if first_result is None and x["result"] != y["result"]:
                first_result = dict(index=index, original=x, projection=y)
        complete = a["observation"] is not None and b["observation"] is not None
        rows.append(
            dict(
                seed=seed,
                episodes={side: value["episode"] for side, value in sides.items()},
                observations={side: value["observation"] for side, value in sides.items()},
                geometry_component_multiset_equal=geometry(a["observation"])
                == geometry(b["observation"])
                if complete
                else None,
                original_locate_cpu_equal=a["original_locate_cpu"] == b["original_locate_cpu"]
                if complete
                else None,
                original_cache_cpu_equal=a["original_cache_cpu"] == b["original_cache_cpu"]
                if complete
                else None,
                original_locate_cpu={
                    side: value["original_locate_cpu"] for side, value in sides.items()
                },
                movement_counts={side: len(value) for side, value in movements.items()},
                first_instruction_difference=first_instruction,
                first_step_difference=first_step,
                first_return_difference=first_result,
                comparison_status="paired_executed" if complete else "unpaired_policy_execution",
            )
        )
    report = dict(
        scope="original_raw_burger_observations_actions_and_original_locate_CPU_replay",
        seeds=rows,
        limits=[
            "No new model or robot execution",
            "No inference from unpaired zero-policy infrastructure attempt",
            "Matching observation/locate does not prove complete planner-state equality",
        ],
    )
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        json.dumps(
            [
                {
                    key: value
                    for key, value in row.items()
                    if key
                    not in (
                        "episodes",
                        "observations",
                        "original_locate_cpu",
                        "first_step_difference",
                        "first_return_difference",
                    )
                }
                for row in rows
            ],
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
