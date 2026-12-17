import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--tarball", type=Path, required=True)
    parser.add_argument("--logiv-source", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--tools", type=Path, required=True)
    parser.add_argument("--dependencies", type=Path, required=True)
    parser.add_argument("--assets", type=Path)
    parser.add_argument("--reference-campaign", type=Path)
    parser.add_argument("--seeds", type=int, nargs="+", default=[100001])
    parser.add_argument("--clip-path", type=Path)
    parser.add_argument("--device-uuid")
    parser.add_argument("--model", default="gpt-4o")
    parser.add_argument("--key-env", default="OPENAI_API_KEY")
    parser.add_argument("--base-url-env", default="OPENAI_BASE_URL")
    parser.add_argument("--build-tools", action="store_true")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--cmake", default="cmake")
    args = parser.parse_args()
    bridge = Path(__file__).resolve().parent
    args.work = args.work.resolve()
    args.work.mkdir(parents=True, exist_ok=False)
    work = args.work / "worker"
    receipt = dict(
        scope="matched_adaptation_LOGIV_reconstructed_core_not_original_20_task_reproduction",
        prepared=False,
        executed=False,
        requested_model=args.model,
        upstream_declared_python=">=3.11",
        actual_python=sys.version,
        python310_compatibility="source_import_and_actual_execution_required_not_metadata_equivalence",
        executions=[],
        commands=[],
    )
    destination = args.work / "execution.json"

    def save():
        destination.write_text(json.dumps(receipt, indent=2), encoding="utf-8")

    def run(command, name):
        save()
        with (args.work / (name + ".log")).open("w", encoding="utf-8") as handle:
            result = subprocess.run(command, stdout=handle, stderr=subprocess.STDOUT)
        receipt["executions"].append(dict(name=name, command=command, returncode=result.returncode))
        save()
        if result.returncode:
            raise SystemExit(result.returncode)

    save()
    command = [
        sys.executable,
        "-X",
        "utf8",
        str(bridge / "compile_once_entry.py"),
        "prepare",
        "--source",
        str(args.source.resolve()),
        "--tarball",
        str(args.tarball.resolve()),
        "--work-root",
        str(work),
        "--seeds",
        *map(str, args.seeds),
    ]
    if args.assets is not None:
        command.extend(["--assets", str(args.assets.resolve())])
    run(command, "prepare_worker")
    run(
        [
            sys.executable,
            "-X",
            "utf8",
            str(bridge / "stage_logiv.py"),
            "--work-root",
            str(work),
            "--logiv-source",
            str(args.logiv_source.resolve()),
        ],
        "stage_logiv",
    )
    receipt["reference_layouts"] = []
    if args.reference_campaign is not None:
        for seed in args.seeds:
            source = args.reference_campaign / "splits" / f"{seed}.json"
            data = json.loads(source.read_bytes())
            if data["seed"] != seed or not data.get("layout_sha256"):
                raise ValueError("invalid_reference_layout:" + str(seed))
            target = work / "campaign/splits" / source.name
            shutil.copyfile(source, target)
            receipt["reference_layouts"].append(
                dict(
                    seed=seed,
                    source=str(source.resolve()),
                    sha256=sha(target),
                    layout_sha256=data["layout_sha256"],
                    scope="evaluation_layout_replay_only_never_passed_to_perception",
                )
            )
    build = [
        sys.executable,
        "-X",
        "utf8",
        str(bridge / "build_symbolic_tools.py"),
        "--dependencies",
        str(args.dependencies.resolve()),
        "--work",
        str(args.tools.resolve()),
        "--logiv-source",
        str(args.logiv_source.resolve()),
        "--cmake",
        args.cmake,
        "--execute",
    ]
    receipt["build_command"] = build
    if args.build_tools:
        run(build, "build_symbolic_tools")
    if args.clip_path is not None and args.device_uuid is not None:
        base = [
            sys.executable,
            "-X",
            "utf8",
            str(bridge / "logiv_entry.py"),
            "--work-root",
            str(work),
            "--logiv-source",
            str(args.logiv_source.resolve()),
            "--clip-path",
            str(args.clip_path.resolve()),
            "--device-uuid",
            args.device_uuid,
            "--downward",
            str(args.tools.resolve() / "FastDownward/fast-downward.py"),
            "--val",
            str(args.tools.resolve() / "VAL_build/bin/Validate"),
            "--model",
            args.model,
            "--key-env",
            args.key_env,
            "--base-url-env",
            args.base_url_env,
        ]
        receipt["commands"] = [base + ["--seed", str(seed)] for seed in args.seeds]
    receipt["prepared"] = True
    save()
    if args.execute:
        if not receipt["commands"] or args.reference_campaign is None or args.assets is None:
            raise ValueError("execution_requires_assets_reference_layouts_clip_and_assigned_device")
        tools = json.loads((args.tools / "entrypoints.json").read_bytes())
        if not (tools.get("built") and tools.get("smoke_tested")):
            raise ValueError("FD_VAL_build_and_official_task_smoke_required")
        for index, command in enumerate(receipt["commands"]):
            run(command, f"logiv_episode_{index:03d}")
        receipt["executed"] = True
        save()
    print(json.dumps({key: receipt[key] for key in ("scope", "prepared", "executed")}))


if __name__ == "__main__":
    main()
