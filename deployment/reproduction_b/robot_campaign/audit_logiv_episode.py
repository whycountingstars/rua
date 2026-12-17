import argparse
import base64
import hashlib
import json
import sys
from pathlib import Path


def read(path):
    return json.loads(path.read_bytes())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--episode", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(args.source.resolve()))
    from logiv.benchmarks import load_task_bundle
    from logiv.core.graph import build_graph
    from logiv.core.symbolic import State
    from logiv.core.verification import Observation, Verifier

    directory = args.episode / "logiv_adapter"
    events = [json.loads(line) for line in (directory / "bridge.jsonl").read_bytes().splitlines()]
    assessments = [row for row in events if row["kind"] == "assessment"]
    binding = next(row["can_arm"] for row in events if row["kind"] == "initial_arm_binding")
    bundle = load_task_bundle("robotwin", "move_can_pot")
    task = bundle.task
    initial = State(
        frozenset(
            atom for atom in task.initial_state.facts if atom[0] not in {"can-arm", "pot-arm"}
        )
        | frozenset(
            {
                ("can-arm", binding, "sauce-can"),
                ("pot-arm", "left" if binding == "right" else "right", "kitchen-pot"),
            }
        )
    )
    plan = tuple(
        task.ground(signature)
        for signature in [
            ("grasp-can", binding, "sauce-can", "kitchen-pot"),
            ("lift-can", binding, "sauce-can"),
            ("place-can-beside-pot", binding, "sauce-can", "kitchen-pot"),
        ]
    )
    graph = build_graph(initial, plan, task.goal)

    class Replay:
        index = 0
        observations = 0
        executed = []

        def observe(self, active=False):
            self.observations += 1
            return Observation()

        def execute(self, action, observation):
            self.executed.append(list(action.signature))
            return self.observe()

        def assess(self, observation, atoms):
            row = assessments[self.index]
            self.index += 1
            assert list(map(list, atoms)) == row["atoms"]
            return dict(zip(map(tuple, row["atoms"]), row["values"], strict=True))

    replay = Replay()
    verifier = Verifier(
        replay,
        replay,
        additional_observations=3,
        tracked_atoms=task.dynamic_atoms,
        static_predicates=bundle.static_predicates,
    )
    result = verifier.verify_and_execute(0, graph, initial)
    executed = any(row["kind"] == "execute" for row in events)
    matched = (
        (
            result.status.value == "FAIL"
            and result.failure.own_effect
            and result.failure.condition.pddl() == "(not (lifted sauce-can))"
            and replay.index == 3
        )
        if executed
        else (result.status.value == "UNRESOLVED" and replay.index == 4 and not replay.executed)
    )
    checks = [dict(name="raw_first_node_failure_replayed", passed=matched)]
    effects = []
    for index, row in enumerate(assessments):
        state = initial.update(dict(zip(map(tuple, row["atoms"]), row["values"], strict=True)))
        effects.append(
            dict(
                index=index,
                unknown=sorted(map(list, state.unknown)),
                effects=[
                    dict(literal=literal.pddl(), truth=state.truth(literal))
                    for literal in sorted(plan[0].effects)
                ],
            )
        )
    calls = []
    for file in sorted((directory / "model_calls").glob("*.request.json")):
        prefix = file.name.removesuffix(".request.json")
        receipt = read(file.with_name(prefix + ".receipt.json"))
        request = read(file)
        response = read(file.with_name(prefix + ".response.json"))
        sha = hashlib.sha256(file.read_bytes()).hexdigest()
        checks.append(dict(name="request_sha:" + prefix, passed=sha == receipt["request_sha256"]))
        image_hashes = []
        for message in request["messages"]:
            if isinstance(message.get("content"), list):
                for item in message["content"]:
                    if item.get("type") == "image_url":
                        encoded = item["image_url"]["url"].split(",", 1)[1]
                        image_hashes.append(hashlib.sha256(base64.b64decode(encoded)).hexdigest())
        usage = receipt["usage"]
        calls.append(
            dict(
                prefix=prefix,
                request_sha256=sha,
                image_sha256=image_hashes,
                reported_model=response["model"],
                response_received=receipt["response_received"],
                wait_seconds=receipt["wait_seconds"],
                usage=usage,
                response_facts=json.loads(response["choices"][0]["message"]["content"])["facts"],
            )
        )
    checks.append(
        dict(
            name="all_receipts_match_bridge_assessments",
            passed=len(calls) == len(assessments)
            and all(
                call["response_facts"] == row["values"]
                for call, row in zip(calls, assessments, strict=True)
            ),
        )
    )
    repeated = calls[1:] if executed else calls
    checks.append(
        dict(
            name="identical_requests_without_intervening_action",
            passed=len(repeated) > 1 and len({call["request_sha256"] for call in repeated}) == 1,
        )
    )
    totals = {
        key: sum(call["usage"][key] for call in calls)
        for key in ["prompt_tokens", "completion_tokens", "total_tokens"]
    }
    totals.update(
        wait_seconds=sum(call["wait_seconds"] for call in calls),
        cached_prompt_tokens=sum(
            call["usage"]["prompt_tokens_details"]["cached_tokens"] for call in calls
        ),
    )
    totals["uncached_prompt_tokens"] = totals["prompt_tokens"] - totals["cached_prompt_tokens"]
    report = dict(
        scope="Recorded_raw_requests_and_original_verifier_CPU_replay_no_new_model_or_robot",
        episode=read(args.episode / "episode.json"),
        checks=checks,
        all_checks_passed=all(row["passed"] for row in checks),
        model_calls=calls,
        totals=totals,
        effect_truths=effects,
        first_node_replay=dict(
            status=result.status.value,
            assessments=replay.index,
            failure=result.failure.condition.pddl() if result.failure else None,
            own_effect=result.failure.own_effect if result.failure else None,
        ),
        source_hashes={
            str(path.relative_to(args.source)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in [
                args.source / "logiv/core/verification.py",
                args.source / "logiv/pddl/robotwin/move_can_pot/domain.pddl",
            ]
        },
        limits=[
            "Model labels are predictions, not physical truth",
            "Only first node replayed; rest of controller remains recorded evidence",
            "Related-only gate does not fix observed false lifted own effect",
            "Active flag in shared-executor adapter does not move camera or robot",
            "Identical request memoization changes stochastic responses; not original-equivalent",
        ],
    )
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        json.dumps(
            dict(
                checks=len(checks),
                passed=report["all_checks_passed"],
                first_node=report["first_node_replay"],
                totals=totals,
            )
        )
    )


if __name__ == "__main__":
    main()
