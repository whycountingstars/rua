import argparse
import hashlib
import json
from dataclasses import replace
from pathlib import Path

from mechanism_controllers import (
    Capability,
    ContractFailure,
    ForkSelector,
    FutureCandidate,
    StageController,
    Step,
    UnsupportedMechanism,
    align,
)


class Scene:
    def __init__(self):
        self.tick, self.observation, self.canceled = 0, 0, 0
        self.limit, self.fresh = 100, True
        self.open, self.empty, self.effect = True, True, True
        self.executed, self.observation_hook = [], None

    def physical_steps(self):
        return self.tick

    def remaining(self):
        return self.limit - self.tick

    def cancel_pending(self):
        self.canceled += 1

    def observe(self):
        if self.fresh:
            self.tick += 1
        self.observation += 1
        if self.observation_hook:
            self.observation_hook(self)
        return dict(
            id=self.observation,
            physical_tick=self.tick,
            grippers_open=self.open,
            empty_ownership=self.empty,
            effect=self.effect,
        )


def action(name, result=None, change=None):
    def execute(scene, receipt):
        scene.tick += 2
        scene.executed.append(name)
        if change:
            change(scene)
        return result if result is not None else dict(ok=True, continuation=dict(object=name))

    return execute


def setup():
    scene = Scene()
    first = Capability(
        "first",
        "1",
        "stage",
        None,
        "placed/v1",
        8,
        action("first"),
        lambda obs, rec: True,
        lambda obs, rec: obs["effect"],
    )
    second = Capability(
        "second",
        "1",
        "stage",
        "placed/v1",
        "done/v1",
        8,
        action("second"),
        lambda obs, rec: obs["effect"],
        lambda obs, rec: True,
    )
    recovery = Capability(
        "recover", "1", "recovery", None, None, 5, action("recover"), lambda obs, rec: True, None
    )
    caps = [first, second, recovery]
    return scene, caps, StageController(caps, scene, scene.observe, scene.remaining)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    results = []

    def record(name, condition, evidence=None):
        results.append(dict(name=name, passed=bool(condition), evidence=evidence))

    scene, caps, controller = setup()
    result = controller.run([Step("a", "first"), Step("b", "second", "a")])
    record(
        "typed_stage_tail_no_replanning",
        result["status"] == "plan_completed"
        and scene.executed == ["first", "second"]
        and len(controller.receipts) == 2,
    )
    receipt = controller.receipts["a"]
    record(
        "three_fresh_postcondition_observations",
        len(receipt.observations) == 3
        and len({obs["physical_tick"] for obs in receipt.observations}) == 3,
    )
    record(
        "observations_charged_to_physical_budget", receipt.physical_steps == 8 and scene.tick == 16
    )
    for label, plan in [
        ("consumed_identifier_rejected", [Step("b", "second", "a")]),
        ("duplicate_identifier_rejected", [Step("c", "first"), Step("c", "first")]),
        ("wrong_order_rejected", [Step("d", "second", "missing")]),
        ("unregistered_capability_rejected", [Step("d", "unknown")]),
    ]:
        try:
            controller.admit(plan)
            passed = False
        except ContractFailure:
            passed = True
        record(label, passed)

    for field in ["open", "empty", "effect"]:
        scene, caps, controller = setup()
        setattr(scene, field, None)
        result = controller.run([Step("a", "first")])
        record(
            "unknown_" + field + "_cannot_issue_receipt",
            result["status"] == "blocked" and not controller.receipts and scene.canceled == 1,
        )

    scene, caps, controller = setup()
    scene.fresh = False
    result = controller.run([Step("a", "first")])
    record(
        "repeated_static_scene_is_not_fresh",
        result["reason"] == "observation_not_fresh" and not scene.executed,
    )

    scene, caps, controller = setup()
    controller.run([Step("a", "first")])
    scene.effect = False
    before = scene.tick
    result = controller.run([Step("b", "second", "a"), Step("c", "first")])
    record(
        "stale_receipt_does_not_authorize_successor",
        result["status"] == "blocked"
        and scene.executed == ["first"]
        and "a" in controller.receipts,
    )
    record("canceled_tail_ids_stay_consumed", {"a", "b", "c"} <= controller.used_ids)
    record("cancel_does_not_reset_spent_budget", scene.tick > before and scene.limit == 100)
    result = controller.run([Step("repair", "recover")])
    record(
        "recovery_retains_progress_without_receipt",
        result["status"] == "plan_completed" and set(controller.receipts) == {"a"},
    )

    scene, caps, controller = setup()
    caps[0] = replace(
        caps[0], execute=action("first", change=lambda s: setattr(s, "effect", False))
    )
    controller = StageController(caps, scene, scene.observe, scene.remaining)
    result = controller.run([Step("a", "first"), Step("b", "second", "a")])
    record(
        "ok_return_is_not_verified_effect",
        result["status"] == "blocked" and not controller.receipts and scene.executed == ["first"],
    )
    record("failed_boundary_cost_preserved", scene.tick == 6 and scene.canceled == 1)

    scene, caps, controller = setup()
    scene.limit = 7
    try:
        controller.run([Step("a", "first")])
        passed = False
    except ContractFailure:
        passed = not scene.executed and not controller.used_ids
    record("budget_rejection_before_execution", passed)

    scene, caps, controller = setup()
    try:
        StageController(
            [replace(caps[2], output_type="fake/v1")], scene, scene.observe, scene.remaining
        )
        passed = False
    except ContractFailure:
        passed = True
    record("recovery_receipt_binding_rejected", passed)

    try:
        ForkSelector(64)
        passed = False
    except UnsupportedMechanism:
        passed = True
    record("missing_future_models_explicitly_unsupported", passed)

    counts = dict(encoder=0)

    def encode(history):
        counts["encoder"] += 1
        return history

    selector = ForkSelector(
        4,
        encode,
        lambda h, a, g: a[-1][0],
        lambda z: z,
        dict(scope="CPU_fixture_NOT_trained_model"),
    )
    cached = dict(chunk="already_generated")
    candidates = [
        FutureCandidate("Reobserve", ((2,),), ((1,),), cached),
        FutureCandidate("Commit", ((2,),), ((0,),), dict(chunk="nominal")),
        FutureCandidate("Replan", ((1,),), ((0,),), dict(chunk="planner")),
    ]
    chosen, scores = selector.select(["history"], candidates)
    record("commit_wins_future_score_tie", chosen.name == "Commit", scores)
    record("visual_history_encoded_once", counts["encoder"] == 1)
    candidates[0] = replace(candidates[0], arm=((3,),))
    chosen, scores = selector.select(["history"], candidates)
    record(
        "reobserve_reuses_exact_cached_payload",
        chosen.name == "Reobserve" and chosen.execution_payload is cached,
    )
    record(
        "common_horizon_pad_and_truncate",
        align(((1,), (2,)), 4) == ((1,), (2,), (2,), (2,))
        and align(((1,), (2,), (3,)), 2) == ((1,), (2,)),
    )
    try:
        selector.select([], [candidates[0]])
        passed = False
    except ContractFailure:
        passed = True
    record("commit_required", passed)
    selector.progress = lambda z: float("nan")
    try:
        selector.select([], candidates)
        passed = False
    except ContractFailure:
        passed = True
    record("unknown_future_score_not_silently_ranked", passed)
    try:
        align(((float("nan"),),), 4)
        passed = False
    except ContractFailure:
        passed = True
    record("nonfinite_trajectory_rejected", passed)
    payload = dict(
        scope="CPU_control_flow_fixtures_no_robot_no_model_accuracy",
        checks=results,
        passed=sum(item["passed"] for item in results),
        total=len(results),
        sources={
            name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
            for name in ["mechanism_controllers.py", Path(__file__).name]
        },
    )
    (args.out / "review.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(dict(passed=payload["passed"], total=payload["total"])))
    if payload["passed"] != payload["total"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
