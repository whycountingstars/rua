import argparse
import functools
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace


def install_timers():
    import api
    import envadapter

    if not Path(envadapter.__file__).resolve().is_relative_to(_WORK / "runtime"):
        raise RuntimeError("runtime_module_path_contamination")
    if not getattr(envadapter, "_rua_source_checked", False):
        original_setup = envadapter.setup

        def setup(*values, **kwargs):
            task = original_setup(*values, **kwargs)
            for name, module in list(sys.modules.items()):
                if name == "envs" or name.startswith("envs."):
                    path = getattr(module, "__file__", None)
                    if path and not Path(path).resolve().is_relative_to(
                        _WORK / "campaign/official"
                    ):
                        task.close_env()
                        raise RuntimeError("environment_module_path_contamination:" + name)
            return task

        envadapter.setup = setup
        envadapter._rua_source_checked = True

    if getattr(api.API, "_rua_timed", False):
        return
    for name in ("observe", "move_pose", "gripper", "wait"):
        original = getattr(api.API, name)

        def timed(original=original, name=name):
            @functools.wraps(original)
            def invoke(self, *values, **kwargs):
                started = time.perf_counter()
                outcome = "raised"
                try:
                    result = original(self, *values, **kwargs)
                    outcome = "returned"
                    return result
                finally:
                    record = dict(
                        method=name,
                        elapsed_seconds=time.perf_counter() - started,
                        sim_steps=self._t.scene.steps,
                        outcome=outcome,
                    )
                    with (self._out / "primitive_timing.jsonl").open("a") as handle:
                        handle.write(json.dumps(record) + "\n")

            return invoke

        setattr(api.API, name, timed())
    api.API._rua_timed = True


def execute(item, bridge):
    sys.path.insert(0, str(bridge))
    from compile_once_entry import worker

    args = SimpleNamespace(
        work_root=Path(item["work_root"]),
        clip_path=Path(item["clip_path"]),
        device_uuid=item["device_uuid"],
        seed=item["seed"],
        operation="episode",
        candidate="F",
        episode_hook=install_timers,
    )
    worker(args)


def descriptor_targets():
    result = {}
    for descriptor in os.listdir("/proc/self/fd"):
        try:
            result[descriptor] = os.readlink("/proc/self/fd/" + descriptor)
        except FileNotFoundError:
            continue
    return result


def main():
    global _WORK
    started = time.perf_counter()
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--bridge", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_bytes())
    identities = {
        (str(Path(item["work_root"]).resolve()), item["device_uuid"], item["clip_path"])
        for item in plan["episodes"]
    }
    if len(identities) != 1:
        raise ValueError("resident_batch_requires_single_workroot_device_and_weights")
    if len({item["seed"] for item in plan["episodes"]}) != len(plan["episodes"]):
        raise ValueError("resident_batch_duplicate_seed")
    _WORK = Path(plan["episodes"][0]["work_root"]).resolve()
    args.out.mkdir(parents=True, exist_ok=False)
    rows = []
    for index, item in enumerate(plan["episodes"]):
        before = time.perf_counter()
        descriptors_before = descriptor_targets()
        execute(item, args.bridge.resolve())
        expected_lock = str(
            _WORK / f"campaign/locks/F__fallback__reproduction__{item['seed']}.lock"
        )
        closed = []
        for descriptor, target in descriptor_targets().items():
            if target == expected_lock and descriptors_before.get(descriptor) != target:
                os.close(int(descriptor))
                closed.append(int(descriptor))
        row = dict(
            index=index,
            item=item,
            process_episode_seconds=time.perf_counter() - before,
            process_elapsed_seconds=time.perf_counter() - started,
            episode_lock_descriptors_closed=closed,
            open_descriptor_count=len(descriptor_targets()),
        )
        rows.append(row)
        (args.out / "timing.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
        print(json.dumps(row), flush=True)
    summary = dict(
        complete=True,
        episodes=len(rows),
        process_seconds=time.perf_counter() - started,
        source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    )
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
