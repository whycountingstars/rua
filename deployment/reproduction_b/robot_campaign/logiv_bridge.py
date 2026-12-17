import base64
import json
import math
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path


class UnsupportedAction(RuntimeError):
    pass


def import_official(source):
    source = Path(source).resolve()
    sys.path.insert(0, str(source))
    import logiv

    if not Path(logiv.__file__).resolve().is_relative_to(source):
        raise RuntimeError("wrong_logiv_source_already_imported")


def encode_png(path):
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def frame_from_evidence(evidence, expected_index=None):
    folders = sorted(
        Path(evidence).glob("observation_*/rgb.png"),
        key=lambda path: int(path.parent.name.rsplit("_", 1)[1]),
    )
    if not folders:
        raise ValueError("current_observation_rgb_missing")
    path = folders[-1]
    if expected_index is not None and path.parent.name != f"observation_{expected_index:02d}":
        raise ValueError("observation_image_index_mismatch")
    calibration = json.loads((path.parent / "calibration.json").read_bytes())
    return (encode_png(path),), calibration, str(path)


def write_event(directory, record):
    if directory is not None:
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        with (directory / "bridge.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def configure_arm(bundle, arm):
    from logiv.core.symbolic import State

    if arm not in {"left", "right"}:
        raise ValueError("invalid_can_arm")
    other = "right" if arm == "left" else "left"
    facts = {
        atom for atom in bundle.task.initial_state.facts if atom[0] not in {"can-arm", "pot-arm"}
    }
    facts.update({("can-arm", arm, "sauce-can"), ("pot-arm", other, "kitchen-pot")})
    return State(frozenset(facts))


def can_arm_from_detection(observation):
    roles = observation.get("roles", {}) if observation.get("ok") is True else {}
    candidates = [role for role in roles.values() if role.get("is_can", 0) > 0.5]
    if len(candidates) != 1:
        raise ValueError("initial_can_identity_unresolved")
    candidate = candidates[0]
    position = candidate.get("position_world", [])
    if (
        candidate.get("found", 0) < 0.5
        or candidate.get("score", 9) >= 0.05
        or len(position) != 3
        or not all(isinstance(value, (int, float)) and math.isfinite(value) for value in position)
    ):
        raise ValueError("initial_can_detection_unreliable")
    return "right" if position[0] > 0 else "left"


@dataclass
class PublicRuntime:
    api: object
    skills: dict
    frames: object
    out: Path | None = None
    extra_actions: dict = field(default_factory=dict)

    def observe(self, active=False):
        from logiv.core.verification import Observation

        raw = self.api.observe()
        images, calibration, source = self.frames()
        robot = {
            "arms": {
                arm: {"ee_pose": self.api.ee_pose(arm), "gripper": self.api.gripper_state(arm)}
                for arm in ("left", "right")
            },
            "same_frame_detection": raw,
            "camera_calibration": calibration,
            "configured_pot_reference_xy": [0.0, 0.0],
            "reference_origin": "released_frozen_skill_POT_XY_not_simulator_pose",
        }
        write_event(self.out, dict(kind="observe", active=active, image_source=source, robot=robot))
        return Observation(images=images, robot=robot, feedback={}, raw=raw)

    def execute(self, action, observation):
        if action.name in self.extra_actions:
            result = self.extra_actions[action.name](self.api, action, observation)
        elif action.name == "grasp-can":
            result = self.skills["grasp_can"](self.api, {"arm": action.arguments[0]})
        elif action.name == "lift-can":
            arm = action.arguments[0]
            pose = self.api.ee_pose(arm)
            target = self.skills["safe_pose"](
                pose[0], pose[1], pose[2] + self.skills["LIFT_DZ"], pose[3:]
            )
            result = {"motion_returned": self.api.move_pose(arm, target)}
        elif action.name == "place-can-beside-pot":
            arm = action.arguments[0]
            result = self.skills["place_can"](self.api, {"arm": arm})
            retreat = self.skills["release_and_retreat"](self.api, {"arm": arm})
            result = {"place": result, "retreat": retreat}
        else:
            write_event(self.out, dict(kind="unsupported_action", signature=list(action.signature)))
            raise UnsupportedAction(action.pddl())
        write_event(self.out, dict(kind="execute", signature=list(action.signature), result=result))
        return self.observe()


@dataclass
class LoggedPerception:
    delegate: object
    out: Path | None

    def assess(self, observation, atoms):
        started = time.monotonic()
        values = self.delegate.assess(observation, atoms)
        write_event(
            self.out,
            dict(
                kind="assessment",
                elapsed_seconds=time.monotonic() - started,
                atoms=[list(atom) for atom in atoms],
                values=[values.get(atom) for atom in atoms],
            ),
        )
        return values


def run_with_api(api, skills, source, perception, planner_factory, validator_factory, frames, out):
    import_official(source)
    from logiv import LOGIV
    from logiv.benchmarks import load_task_bundle
    from logiv.core.verification import Verifier

    bundle = load_task_bundle("robotwin", "move_can_pot")
    runtime = PublicRuntime(api, skills, frames, out)
    first = runtime.observe()
    arm = can_arm_from_detection(first.raw)
    initial = configure_arm(bundle, arm)
    descriptions = getattr(perception, "object_descriptions", None)
    if isinstance(descriptions, dict):
        descriptions["sauce-can"] = (
            "The sauce can actor named can in RoboTwin move_can_pot; "
            f"assigned to the {arm} arm from the initial public detector observation."
        )
    write_event(out, dict(kind="initial_arm_binding", can_arm=arm, source="public_detection"))
    task = bundle.task
    verifier = Verifier(
        runtime,
        LoggedPerception(perception, out),
        additional_observations=3,
        tracked_atoms=task.dynamic_atoms,
        static_predicates=bundle.static_predicates,
    )
    controller = LOGIV(
        planner_factory(task), validator_factory(task), verifier, execution_budget=12
    )
    try:
        result = controller.run(initial, task.goal)
        payload = {
            "status": "success" if result.outcome.value == "SUCCESS" else "failed",
            "failure_code": None if result.outcome.value == "SUCCESS" else result.reason,
            "logiv_reason": result.reason,
            "rounds": result.rounds,
            "completed": [list(action.signature) for action in result.completed],
            "failures": [
                {"kind": failure.kind.value, "node": failure.node} for failure in result.failures
            ],
        }
    except UnsupportedAction as error:
        payload = {"status": "failed", "failure_code": "unsupported_action:" + str(error)}
    write_event(out, dict(kind="controller_result", **payload))
    return payload
