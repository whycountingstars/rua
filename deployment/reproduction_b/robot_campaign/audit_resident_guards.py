import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--entry", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out = args.out.resolve()
    args.out.mkdir(parents=True, exist_ok=False)
    spec = importlib.util.spec_from_file_location("B_readonly_measured_entry", args.entry)
    entry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entry)
    work = args.out / "fixture_work"
    base = dict(work_root=str(work), device_uuid="fixture-GPU", clip_path="fixture-weight", seed=1)
    before = {"0": "stdin", "1": "stdout", "2": "stderr"}
    current = dict(before)
    closed, calls, checks = [], [], []

    def listdir(path):
        return [*current, str(max(map(int, current)) + 1)]

    def readlink(path):
        key = path.rsplit("/", 1)[-1]
        if key not in current:
            raise FileNotFoundError(path)
        return current[key]

    def close(descriptor):
        current.pop(str(descriptor))
        closed.append(descriptor)

    def execute(item, bridge):
        calls.append(item)
        current["3"] = str(work / f"campaign/locks/F__fallback__reproduction__{item['seed']}.lock")

    entry.os = SimpleNamespace(listdir=listdir, readlink=readlink, close=close)
    entry.execute = execute
    original_argv = sys.argv[:]

    def run(label, episodes):
        plan = args.out / (label + ".json")
        plan.write_text(json.dumps(dict(episodes=episodes)), encoding="utf-8")
        sys.argv = [
            str(args.entry),
            "--plan",
            str(plan),
            "--bridge",
            str(args.out),
            "--out",
            str(args.out / (label + "_result")),
        ]
        with contextlib.redirect_stdout(io.StringIO()):
            entry.main()

    try:
        run("live_fd_reuse", [base])
        checks.append(
            dict(
                name="new_episode_lock_reused_temporary_directory_fd_is_closed",
                passed=closed == [3] and current == before,
                closed=closed[:],
            )
        )
        cases = [
            ("mixed_roots", [base, dict(base, seed=2, work_root=str(args.out / "other"))]),
            ("mixed_devices", [base, dict(base, seed=2, device_uuid="another-GPU")]),
            ("mixed_weights", [base, dict(base, seed=2, clip_path="another-weight")]),
            ("duplicate_seed", [base, base]),
        ]
        for label, episodes in cases:
            count = len(calls)
            try:
                run(label, episodes)
            except ValueError as error:
                checks.append(dict(name=label, passed=len(calls) == count, error=str(error)))
            else:
                checks.append(dict(name=label, passed=False))
    finally:
        sys.argv[:] = original_argv
    report = dict(
        scope="B_CPU_fixture_actual_A_guard_code_no_worker_model_or_GPU",
        entry_sha256=hashlib.sha256(args.entry.read_bytes()).hexdigest(),
        checks=checks,
        all_passed=all(item["passed"] for item in checks),
        limitations=[
            "FD OS layer is a fixture of the Linux directory-FD reuse case",
            "Real per-episode FD counts and simulation cleanup remain to be checked in A run",
        ],
    )
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
