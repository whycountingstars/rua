import hashlib
import json
import math
import time
from pathlib import Path

CONTRACTS = {}


def admitted(components, contract):
    field, expected = contract["field"], contract["values"]
    if not isinstance(components, list) or len(components) != len(expected):
        return False
    values = []
    for component in components:
        if not isinstance(component, dict):
            return False
        value = component.get(field)
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            return False
        values.append(value)
        position = component.get("position_world")
        if not isinstance(position, list) or len(position) != 3:
            return False
        if not all(
            isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)
            for x in position
        ):
            return False
    return sorted(values) == expected


def install_projection(work, contracts):
    import observe

    original = observe.observe
    original_assignment = observe.pf.assign_roles
    skill = work / "campaign/candidates/F/skills.py"
    digest = hashlib.sha256(skill.read_bytes()).hexdigest()
    contract = contracts.get(digest)
    if contract is None:
        raise ValueError("projection_requires_audited_frozen_skill_contract")

    def projected(task, detect, role_names, out=None):
        captured = []
        started = time.perf_counter()
        state = dict(admitted=False, reason="components_not_ready", clip_evaluated=False)

        def detection(*args):
            components, table = detect(*args)
            captured.append(components)
            return components, table

        def assignment(crops, names):
            components = captured[-1] if captured else None
            if len(names) == len(contract["values"]) and admitted(components, contract):
                state.update(admitted=True, reason="unique_complete_geometry_tags")
                roles = sorted(names)
                return (
                    {role: index for index, role in enumerate(roles)},
                    {role: None for role in roles},
                )
            state.update(reason="geometry_contract_not_met_fallback", clip_evaluated=True)
            return original_assignment(crops, names)

        observe.pf.assign_roles = assignment
        try:
            result = original(task, detection, role_names, out)
            if result.get("ok") is True and state["admitted"]:
                result["role_assignment_source"] = "geometry_projection_role_names_not_classified"
            return result
        finally:
            observe.pf.assign_roles = original_assignment
            state.update(elapsed_seconds=time.perf_counter() - started, skill_sha256=digest)
            if out is not None:
                (Path(out) / "projection.json").write_text(json.dumps(state, indent=2))

    observe.observe = projected


def main():
    import argparse
    import sys
    from types import SimpleNamespace

    parser = argparse.ArgumentParser()
    parser.add_argument("--bridge", type=Path, required=True)
    parser.add_argument("--work-root", type=Path, required=True)
    parser.add_argument("--clip-path", type=Path, required=True)
    parser.add_argument("--device-uuid", required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--contracts", type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.bridge.resolve()))
    import measured_entry
    from compile_once_entry import worker
    from measured_entry import install_timers

    contracts = json.loads(args.contracts.read_bytes())
    measured_entry._WORK = args.work_root.resolve()

    def hook():
        install_timers()
        install_projection(args.work_root.resolve(), contracts)

    item = SimpleNamespace(
        work_root=args.work_root,
        clip_path=args.clip_path,
        device_uuid=args.device_uuid,
        seed=args.seed,
        operation="episode",
        candidate="F",
        episode_hook=hook,
    )
    worker(item)


if __name__ == "__main__":
    main()
