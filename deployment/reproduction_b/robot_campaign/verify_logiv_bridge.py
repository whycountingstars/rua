import argparse
import ast
import hashlib
import json
from collections import deque
from itertools import product
from pathlib import Path
from types import SimpleNamespace

from logiv_bridge import (
    PublicRuntime,
    UnsupportedAction,
    can_arm_from_detection,
    configure_arm,
    frame_from_evidence,
    import_official,
    run_with_api,
)
from logiv_entry import RecordedClient


class FixturePlanner:
    def __init__(self, task):
        self.task = task
        self.actions = []
        for name, schema in task.actions.items():
            choices = [
                [obj for obj, actual in task.objects.items() if task.is_type(actual, kind)]
                for kind in schema.parameters.values()
            ]
            self.actions.extend(task.ground((name, *args)) for args in product(*choices))

    def plan(self, state, goal, excluded=frozenset()):
        if state.unknown:
            raise ValueError("fixture_planner_cannot_plan_unknown")
        frontier = deque([(state, ())])
        visited = {state.facts}
        while frontier:
            current, plan = frontier.popleft()
            if current.holds(goal) and tuple(action.signature for action in plan) not in excluded:
                return plan
            for action in self.actions:
                if not current.holds(action.preconditions):
                    continue
                after = action.apply(current)
                if after.facts not in visited:
                    visited.add(after.facts)
                    frontier.append((after, plan + (action,)))
        return None


class FixtureValidator:
    def validate(self, state, plan, goal):
        from logiv.planning import Validation

        for index, action in enumerate(plan):
            if not state.holds(action.preconditions):
                return Validation(False, index, "fixture_precondition")
            state = action.apply(state)
        return Validation(state.holds(goal))


class FixtureWorld:
    def __init__(self, initial, disturbance=False, unknown=False):
        self.state = initial
        self.disturbance = disturbance
        self.unknown = unknown
        self.actions = []
        self.observations = 0

    def observe(self, active=False):
        from logiv.core.verification import Observation

        self.observations += 1
        return Observation(raw={"fixture_only": True})

    def execute(self, action, observation):
        self.actions.append(action.signature)
        self.state = action.apply(self.state)
        if self.disturbance and action.name == "lift-can":
            self.state = self.state.update({("pot-aligned", "kitchen-pot"): False})
            self.disturbance = False
        return self.observe()

    def assess(self, observation, atoms):
        return {atom: None if self.unknown else atom in self.state.facts for atom in atoms}


class PublicFixture:
    def __init__(self, sign=1):
        self.sign = sign
        self.calls = []

    def __getattr__(self, name):
        raise AssertionError("forbidden_or_unexpected_api_access:" + name)

    def observe(self):
        self.calls.append("observe")
        return {
            "ok": True,
            "roles": {
                "can": {
                    "is_can": 1,
                    "found": 1,
                    "score": 0.01,
                    "position_world": [self.sign * 0.2, 0.0, 0.8],
                }
            },
        }

    def ee_pose(self, arm):
        return [0, 0, 0.9, 1, 0, 0, 0]

    def gripper_state(self, arm):
        return {"commanded": 1.0, "measured": 1.0, "open": True}

    def move_pose(self, arm, pose):
        self.calls.append(("move_pose", arm, pose))
        return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    import_official(args.source)
    from logiv import LOGIV
    from logiv.benchmarks import load_task_bundle
    from logiv.core.verification import Verifier

    bundle = load_task_bundle("robotwin", "move_can_pot")
    task = bundle.task
    checks = []
    results = []

    def check(name, passed):
        checks.append({"name": name, "passed": bool(passed)})

    for name, disturbance, unknown in (
        ("undisturbed_fixture", False, False),
        ("pot_displaced_fixture", True, False),
        ("unknown_fixture", False, True),
    ):
        world = FixtureWorld(task.initial_state, disturbance, unknown)
        verifier = Verifier(
            world,
            world,
            tracked_atoms=task.dynamic_atoms,
            static_predicates=bundle.static_predicates,
        )
        result = LOGIV(FixturePlanner(task), FixtureValidator(), verifier, 12).run(
            task.initial_state, task.goal
        )
        results.append(
            dict(
                name=name,
                outcome=result.outcome.value,
                reason=result.reason,
                rounds=result.rounds,
                failures=len(result.failures),
                actions=world.actions,
                observations=world.observations,
            )
        )
        if unknown:
            check("unknown_retained_and_stops", result.reason == "UNRESOLVED" and not world.actions)
            check("four_observations_unknown", world.observations == 4)
        elif disturbance:
            names = [signature[0] for signature in world.actions]
            check("causal_repair_fixture_succeeds", result.outcome.value == "SUCCESS")
            check("repair_grasps_then_aligns_pot", names[2:4] == ["grasp-pot", "align-pot"])
            check("retains_can_grasp", names.count("grasp-can") == 1)
            check("records_detected_failure", len(result.failures) == 1)
        else:
            check("nominal_fixture_succeeds", result.outcome.value == "SUCCESS")
            check("nominal_three_actions", len(world.actions) == 3)
    for arm, sign in (("left", -1), ("right", 1)):
        api = PublicFixture(sign)
        check("arm_from_public_detection_" + arm, can_arm_from_detection(api.observe()) == arm)
        initial = configure_arm(bundle, arm)
        check("arm_rebinding_" + arm, ("can-arm", arm, "sauce-can") in initial.facts)
        public = PublicRuntime(api, {}, lambda: (("data:image/png;base64,fixture",), {}, "fixture"))
        observation = public.observe()
        check("no_hidden_feedback_" + arm, not observation.feedback)
        action = task.ground(("grasp-pot", "right", "kitchen-pot"))
        try:
            public.execute(action, observation)
        except UnsupportedAction:
            check("unsupported_pot_repair_explicit_" + arm, True)
        else:
            check("unsupported_pot_repair_explicit_" + arm, False)
    for label, detection in (
        ("missing", {"ok": False}),
        ("low_confidence", {"ok": True, "roles": {"can": {"is_can": 1, "found": 1}}}),
        (
            "nonfinite",
            {
                "ok": True,
                "roles": {
                    "can": {
                        "is_can": 1,
                        "found": 1,
                        "score": 0.01,
                        "position_world": [float("nan"), 0, 0],
                    }
                },
            },
        ),
    ):
        try:
            can_arm_from_detection(detection)
        except ValueError:
            check("reject_initial_" + label, True)
        else:
            check("reject_initial_" + label, False)
    for outcome, accept_grasp in (("success", True), ("failed", False)):
        api = PublicFixture(-1)
        world = FixtureWorld(task.initial_state)

        def grasp(_api, arguments, world=world, accept_grasp=accept_grasp):
            if accept_grasp:
                world.state = task.ground(
                    ("grasp-can", arguments["arm"], "sauce-can", "kitchen-pot")
                ).apply(world.state)
            return {"ok": True}

        def move(arm, pose, world=world):
            world.state = task.ground(("lift-can", arm, "sauce-can")).apply(world.state)
            return True

        def place(_api, arguments, world=world):
            world.state = task.ground(
                ("place-can-beside-pot", arguments["arm"], "sauce-can", "kitchen-pot")
            ).apply(world.state)
            return {"ok": True}

        api.move_pose = move
        skills = {
            "grasp_can": grasp,
            "place_can": place,
            "release_and_retreat": lambda *_: {"ok": True},
            "LIFT_DZ": 0.035,
            "safe_pose": lambda x, y, z, q: [x, y, z, *q],
        }
        result = run_with_api(
            api,
            skills,
            args.source,
            world,
            FixturePlanner,
            lambda _: FixtureValidator(),
            lambda: (("data:image/png;base64,fixture",), {}, "fixture"),
            args.out / ("public_bridge_" + outcome),
        )
        check("public_api_end_to_end_" + outcome, result["status"] == outcome)
        if not accept_grasp:
            check("ok_return_cannot_override_evidence", result["status"] != "success")
    frames = args.out / "frame_binding"
    for index in range(2):
        directory = frames / f"observation_{index:02d}"
        directory.mkdir(parents=True)
        (directory / "rgb.png").write_bytes(b"fixture_bytes_not_real_image")
        (directory / "calibration.json").write_text("{}", encoding="utf-8")
    check("current_frame_accepted", bool(frame_from_evidence(frames, 1)[0]))
    try:
        frame_from_evidence(frames, 0)
    except ValueError:
        check("stale_frame_rejected", True)
    else:
        check("stale_frame_rejected", False)

    class FixtureClient:
        def __init__(self, failing=False):
            self.chat = self
            self.completions = self
            self.failing = failing

        def with_options(self, **options):
            return self

        def create(self, **request):
            if self.failing:
                raise TimeoutError("fixture_timeout")
            return SimpleNamespace(
                model_dump=lambda **_: {
                    "usage": {"prompt_tokens": 17, "completion_tokens": 3, "total_tokens": 20},
                    "choices": [{"message": {"content": "fixture"}}],
                }
            )

    for failing in (False, True):
        directory = args.out / ("usage_failed" if failing else "usage_success")
        client = RecordedClient(FixtureClient(failing), directory)
        try:
            client.with_options(max_retries=0).chat.completions.create(model="fixture", messages=[])
        except TimeoutError:
            pass
        receipt = json.loads((directory / "request_0000.receipt.json").read_bytes())
        if failing:
            check("failed_call_usage_unknown", receipt["usage"] is None)
            check("failed_call_wait_retained", receipt["wait_seconds"] is not None)
        else:
            check("usage_raw_total_preserved", receipt["usage"]["total_tokens"] == 20)
            check("raw_response_retained", (directory / "request_0000.response.json").is_file())
    hashes = {}
    for path in sorted(args.source.rglob("*.py")):
        ast.parse(path.read_text(encoding="utf-8"), feature_version=(3, 10))
        hashes[str(path.relative_to(args.source))] = hashlib.sha256(path.read_bytes()).hexdigest()
    check("official_python310_syntax_only_not_runtime_support", len(hashes) == 17)
    payload = dict(
        scope="CPU_fixture_contract_not_robot_reproduction",
        all_passed=all(row["passed"] for row in checks),
        checks=checks,
        results=results,
        official_python_hashes=hashes,
        limits=["fixture_BFS_not_FastDownward", "fixture_validator_not_VAL", "no_sim_no_model"],
    )
    (args.out / "verification.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({"all_passed": payload["all_passed"], "checks": len(checks)}))
    if not payload["all_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
