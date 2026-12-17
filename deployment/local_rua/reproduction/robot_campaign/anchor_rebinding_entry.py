import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

from anchor_rebinding_policy import rebind

SKILL_SHA = "b433f9bed65023d53857530ef2e2a78c96f1de06b49c1a23451f7c054cfe6e7c"


def install(work, arm, offset_y):
    import api
    import validate
    from anchor_rebinding_apparatus import translate

    original_observe, original_load = api.API.observe, validate.load_skills
    state = {"observations": [], "intervened": False, "bound": None}

    def observe(self):
        result = original_observe(self)
        state["observations"].append(copy.deepcopy(result))
        if not state["intervened"]:
            state["intervened"] = True
            translate(self._t, offset_y, self._out)
        return result

    def load(code):
        if hashlib.sha256(code.encode()).hexdigest() != SKILL_SHA:
            raise ValueError("anchor_skill_source_mismatch")
        namespace, atoms = original_load(code)
        if arm == "original":
            return namespace, atoms
        original_locate = namespace["locate_can"]

        if arm == "sensor_probe":

            def probe(robot_api):
                info = original_locate(robot_api, {})
                after = robot_api.observe()
                rebound, evidence = rebind(info, state["observations"][0], after)
                record = dict(
                    arm=arm,
                    original_locate=info,
                    rebound=rebound,
                    **evidence,
                    measurement_only=True,
                )
                with (work / "campaign/anchor_sensor_decisions.jsonl").open("a") as handle:
                    handle.write(json.dumps(record) + "\n")
                return {"status": "failed", "failure_code": "measurement_only_no_policy"}

            namespace["fallback"] = probe
            return namespace, atoms

        def locate(robot_api, values):
            info = original_locate(robot_api, values)
            if "target_x" not in info or "target_y" not in info:
                return info
            if state["bound"] is None:
                before = state["observations"][0]
                after = robot_api.observe()
                rebound, evidence = rebind(info, before, after)
                state["bound"] = evidence
                state["bound"]["target_delta"] = (
                    [rebound["target_x"] - info["target_x"], rebound["target_y"] - info["target_y"]]
                    if rebound is not None
                    else None
                )
                with (work / "campaign/anchor_sensor_decisions.jsonl").open("a") as handle:
                    handle.write(json.dumps(dict(arm=arm, **state["bound"])) + "\n")
            if arm == "observe_control":
                return info
            if state["bound"]["status"] != "measured":
                return {"ok": False, "error": "anchor_evidence_unknown"}
            result = dict(info)
            delta = state["bound"]["target_delta"]
            result["target_x"] = round(info["target_x"] + delta[0], 4)
            result["target_y"] = round(info["target_y"] + delta[1], 4)
            return result

        namespace["locate_can"] = locate
        return namespace, atoms

    api.API.observe, validate.load_skills = observe, load


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bridge", type=Path, required=True)
    parser.add_argument("--work-root", type=Path, required=True)
    parser.add_argument("--clip-path", type=Path, required=True)
    parser.add_argument("--device-uuid", required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument(
        "--arm", choices=["original", "observe_control", "rebind", "sensor_probe"], required=True
    )
    parser.add_argument("--offset-y", type=float, choices=[-0.06, 0.0, 0.06], required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_bytes())
    for name, expected in manifest["files_sha256"].items():
        if hashlib.sha256((Path(__file__).parent / name).read_bytes()).hexdigest() != expected:
            raise ValueError("anchor_delivery_changed:" + name)
    for name, expected in manifest["bridge_sha256"].items():
        if hashlib.sha256((args.bridge / name).read_bytes()).hexdigest() != expected:
            raise ValueError("anchor_bridge_changed:" + name)
    sys.path.insert(0, str(args.bridge.resolve()))
    import measured_entry
    from compile_once_entry import worker

    measured_entry._WORK = args.work_root.resolve()

    def hook():
        measured_entry.install_timers()
        install(args.work_root.resolve(), args.arm, args.offset_y)

    worker(
        SimpleNamespace(
            work_root=args.work_root,
            clip_path=args.clip_path,
            device_uuid=args.device_uuid,
            seed=args.seed,
            operation="episode",
            candidate="F",
            episode_hook=hook,
        )
    )


if __name__ == "__main__":
    main()
