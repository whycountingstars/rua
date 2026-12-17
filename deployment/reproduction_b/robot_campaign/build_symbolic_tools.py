import argparse
import hashlib
import json
import subprocess
import sys
import tarfile
from pathlib import Path


def extract(archive, destination):
    destination.mkdir(parents=True, exist_ok=False)
    with tarfile.open(archive) as handle:
        for member in handle.getmembers():
            if member.isdir():
                continue
            if not member.isfile():
                raise ValueError("source_archive_nonregular_member:" + member.name)
            relative = Path(*Path(member.name).parts[1:])
            target = (destination / relative).resolve()
            if not target.is_relative_to(destination.resolve()):
                raise ValueError("source_archive_path_escape")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(handle.extractfile(member).read())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dependencies", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--cmake", default="cmake")
    parser.add_argument("--logiv-source", type=Path)
    args = parser.parse_args()
    if args.execute and not sys.platform.startswith("linux"):
        raise ValueError("Linux_build_entry_requires_Linux")
    args.work = args.work.resolve()
    args.work.mkdir(parents=True, exist_ok=False)
    metadata = json.loads((args.dependencies / "dependencies.json").read_bytes())
    for name in ("FastDownward", "VAL"):
        row = next(row for row in metadata if row["name"] == name)
        archive = args.dependencies / row["file"]
        if hashlib.sha256(archive.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError("dependency_source_hash_mismatch:" + name)
        extract(archive, args.work / name)
    fd = args.work / "FastDownward"
    val = args.work / "VAL"
    fd_build, val_build = fd / "builds/release", args.work / "VAL_build"
    commands = [
        [
            args.cmake,
            "-S",
            str(fd / "src"),
            "-B",
            str(fd_build),
            "-DCMAKE_BUILD_TYPE=Release",
            "-DUSE_LP=NO",
        ],
        [args.cmake, "--build", str(fd_build), "--parallel", "2"],
        [
            args.cmake,
            "-S",
            str(val),
            "-B",
            str(val_build),
            "-DCMAKE_BUILD_TYPE=Release",
            "-DSUPPORT_EXTERNALS=OFF",
        ],
        [args.cmake, "--build", str(val_build), "--target", "Validate", "--parallel", "2"],
    ]
    receipt = dict(
        sources_sha_verified=True,
        built=False,
        smoke_tested=False,
        commands=commands,
        downstream_python=str(fd / "fast-downward.py"),
        VAL_binary=str(val_build / "bin/Validate"),
        notes=[
            "CMake3.31.6_available_in_B_wheelhouse",
            "CXX20_compiler_required_for_FD",
            "VAL_CXX14_no_external_solver",
            "no_system_install_no_GPU_two_CPU_threads",
        ],
        executions=[],
    )

    def save():
        (args.work / "entrypoints.json").write_text(
            json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    save()
    if args.execute:
        for index, command in enumerate(commands):
            with (args.work / f"build_{index}.log").open("w", encoding="utf-8") as log:
                result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
            receipt["executions"].append(dict(command=command, returncode=result.returncode))
            save()
            if result.returncode:
                raise SystemExit(result.returncode)
        receipt["built"] = True
        receipt["binary_sha256"] = {
            str(path.relative_to(args.work)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (fd_build / "bin/downward", val_build / "bin/Validate")
        }
        save()
        if args.logiv_source is not None:
            sys.path.insert(0, str(args.logiv_source.resolve()))
            from logiv.benchmarks import load_task_bundle
            from logiv.planning import VAL, FastDownward

            task = load_task_bundle("robotwin", "move_can_pot").task
            plan = FastDownward(task, fd / "fast-downward.py").plan(task.initial_state, task.goal)
            receipt["smoke_plan"] = None if plan is None else [list(a.signature) for a in plan]
            receipt["smoke_tested"] = (
                plan is not None
                and VAL(task, str(val_build / "bin/Validate"))
                .validate(task.initial_state, plan, task.goal)
                .valid
            )
            save()
            if not receipt["smoke_tested"]:
                raise SystemExit(1)
    print(json.dumps({key: receipt[key] for key in ("built", "smoke_tested")}))


if __name__ == "__main__":
    main()
