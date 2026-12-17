import argparse
import hashlib
import json
import os
import runpy
import shutil
import subprocess
import sys
import tarfile
from datetime import datetime, timezone
from pathlib import Path

TARBALL_SHA = "e07f85c80d37661a7886d78d1c06d6fbe170e4401804ef7ee7b94634f660401a"
CLIP_SHA = "40d365715913c9da98579312b702a82c18be219cc2a73407c4526f58eba950af"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def verify_runtime(runtime):
    manifest = json.loads((runtime / "MANIFEST.json").read_bytes())
    for name, expected in manifest["files"].items():
        require(sha(runtime / name) == expected, f"runtime_hash_mismatch:{name}")
    return len(manifest["files"])


def extract_official(archive, destination):
    require(sha(archive) == TARBALL_SHA, "official_tarball_hash_mismatch")
    destination.mkdir(parents=True, exist_ok=False)
    with tarfile.open(archive) as handle:
        for member in handle.getmembers():
            if not member.isfile() or Path(member.name).name.startswith("._"):
                continue
            relative = Path(*Path(member.name).parts[1:])
            path = (destination / relative).resolve()
            require(path.is_relative_to(destination.resolve()), "archive_path_escape")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(handle.extractfile(member).read())


def prepare(args):
    source, work = args.source.resolve(), args.work_root.resolve()
    skill = source / "frozen_skills" / args.skill
    manifest = json.loads((skill / "MANIFEST.json").read_bytes())
    for name, expected in manifest["files"].items():
        require(sha(skill / name) == expected, f"frozen_skill_hash_mismatch:{name}")
    used = set()
    for key in ("exam_seeds", "val_seeds", "dev_seeds", "caller_check_seeds"):
        used.update(manifest.get(key, []))
    require(len(args.seeds) == len(set(args.seeds)), "duplicate_seeds")
    require(all(100000 <= seed < 1000000 for seed in args.seeds), "seed_outside_measurement_range")
    require(not used.intersection(args.seeds), "seed_seen_during_skill_development")
    work.mkdir(parents=True, exist_ok=False)
    runtime = work / "runtime"
    shutil.copytree(source / "runtime", runtime)
    checked = verify_runtime(runtime)
    campaign = work / "campaign"
    for name in (
        "splits",
        "candidates/F",
        "results",
        "logs",
        "evidence",
        "evidence_replay",
        "locks",
        "scratch",
        "audit",
        "broker/pending",
        "broker/done",
    ):
        (campaign / name).mkdir(parents=True, exist_ok=False)
    extract_official(args.tarball.resolve(), campaign / "official")
    config = json.loads(
        (source / "data/protocol_A" / manifest["campaign_id"] / "campaign.json").read_bytes()
    )
    reference_environment = config.pop("environment")
    config.update(
        campaign_id="rootless_reuse_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
        runtime_version="5.9.0",
        runtime_manifest_sha256=sha(runtime / "MANIFEST.json"),
        reuse_of=manifest["campaign_id"],
        reproduction_scope="released_frozen_skill_F_new_robot_episodes_environment_repro_not_paper_score",
        environment={"status": "not_yet_executed", "reference": reference_environment},
    )
    save(campaign / "campaign.json", config)
    task = json.loads((source / "tasks" / f"{manifest['skill_name']}.json").read_bytes())
    save(campaign / "roles.json", task["roles"])
    for name in ("skills.py", "perception.py", "SKILL.md", "MANIFEST.json"):
        shutil.copyfile(skill / name, campaign / "candidates/F" / name)
    commands = [
        [
            sys.executable,
            "-X",
            "utf8",
            "-B",
            str(runtime / "task_card.py"),
            "--campaign",
            str(campaign),
            "extract",
        ],
        [
            sys.executable,
            "-X",
            "utf8",
            "-B",
            str(runtime / "task_card.py"),
            "--campaign",
            str(campaign),
            "finalize",
            "--roles",
            str(campaign / "roles.json"),
            "--instruction",
            task["instruction"],
        ],
    ]
    logs = []
    for command in commands:
        result = subprocess.run(
            command, capture_output=True, text=True, encoding="utf-8", timeout=30
        )
        logs.append(
            dict(
                command=command,
                returncode=result.returncode,
                stdout=result.stdout,
                stderr=result.stderr,
            )
        )
        save(work / "task_card_commands.json", logs)
        require(result.returncode == 0, "official_task_card_failed_see_logs")
    linked = False
    if args.assets is not None:
        assets = args.assets.resolve()
        require(assets.is_dir(), "assets_directory_missing")
        official_assets = campaign / "official/assets"
        if official_assets.exists():
            official_assets.rename(campaign / "official_source_assets_scripts")
        official_assets.symlink_to(assets, target_is_directory=True)
        linked = True
    script = Path(__file__).resolve()
    base = [
        "<linux-python>",
        str(script),
        "worker",
        "--work-root",
        str(work),
        "--clip-path",
        "<CLIP-ViT-B-32.pt>",
        "--device-uuid",
        "<assigned-GPU-UUID>",
    ]
    actions = []
    for seed in args.seeds:
        actions.append(base + ["--operation", "materialize", "--seed", str(seed)])
        actions.append(base + ["--operation", "episode", "--seed", str(seed)])
    save(
        work / "execution_plan.json",
        dict(
            runtime_root=str(work),
            runtime_files_verified=checked,
            campaign=str(campaign),
            task=task["task"],
            skill=args.skill,
            seeds=args.seeds,
            frozen_files_sha256=manifest["files"],
            assets_linked=linked,
            requires_linux=True,
            robot_run_completed=False,
            commands=actions,
            modifications=[
                "No official runtime/skill source edits. "
                "Worker sets common.CLIP_PATH before imports.",
                "Worker sets slots.N_SLOTS=1 and RSI_REMOTE_ROOT to private work root.",
                "Direct official materialize/episode bypass author-account/SSH coordinator only.",
                "New task card generated by official extractor/finalizer; "
                "historical split layouts absent.",
                "Environment fingerprint recorded separately; "
                "different GPU/build is a reproduction deviation.",
            ],
            missing=[
                "assets_link" if not linked else None,
                "Linux_render_and_cuRobo_environment",
                "CLIP_binary",
            ],
        ),
    )
    print(
        json.dumps(
            dict(
                prepared=True,
                robot_run=False,
                runtime_files_checked=checked,
                campaign=str(campaign),
            )
        )
    )


def worker(args):
    require(sys.platform.startswith("linux"), "official_worker_requires_linux_fcntl_and_signals")
    require(os.geteuid() != 0, "this_entry_requires_nonroot_personal_account")
    work = args.work_root.resolve()
    plan = json.loads((work / "execution_plan.json").read_bytes())
    require(args.seed in plan["seeds"], "seed_not_in_frozen_execution_plan")
    require((work / "campaign/official/assets").is_dir(), "link_actual_assets_before_execution")
    require(sha(args.clip_path) == CLIP_SHA, "CLIP_binary_hash_mismatch")
    runtime = work / "runtime"
    verify_runtime(runtime)
    candidate = getattr(args, "candidate", "F")
    for name, expected in plan["frozen_files_sha256"].items():
        require(
            sha(work / "campaign/candidates" / candidate / name) == expected,
            f"candidate_hash_mismatch:{name}",
        )
    os.environ["RSI_REMOTE_ROOT"] = str(work)
    os.environ["CUDA_VISIBLE_DEVICES"] = args.device_uuid
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(runtime))
    import common

    common.CLIP_PATH = str(args.clip_path.resolve())
    import slots

    slots.N_SLOTS = 1
    slots.SLOT_DIR = work / "slots"
    from envfp import fingerprint

    fingerprint_data = fingerprint()
    save(
        work / f"execution_environment_{args.operation}_{args.seed}.json",
        dict(
            **fingerprint_data,
            device_uuid=args.device_uuid,
            slots=1,
            clip_sha256=CLIP_SHA,
            official_sources_unmodified=True,
            candidate=candidate,
            scope=("original_frozen_skill" if candidate == "F" else "matched_adaptation"),
            worker_override=common.CLIP_PATH,
        ),
    )
    campaign = str(work / "campaign")
    if args.operation == "materialize":
        sys.argv = [
            str(runtime / "materialize.py"),
            "--campaign",
            campaign,
            "--split",
            "new_reproduction",
            "--seeds",
            str(args.seed),
        ]
        runpy.run_path(str(runtime / "materialize.py"), run_name="__main__")
    else:
        require((work / "campaign/splits" / f"{args.seed}.json").is_file(), "materialize_first")
        if getattr(args, "episode_hook", None) is not None:
            args.episode_hook()
        sys.argv = [
            str(runtime / "episode.py"),
            "--campaign",
            campaign,
            "--candidate",
            getattr(args, "candidate", "F"),
            "--seed",
            str(args.seed),
            "--mode",
            "fallback",
            "--stage",
            "reproduction",
        ]
        runpy.run_path(str(runtime / "episode.py"), run_name="__main__")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--tarball", type=Path, required=True)
    p.add_argument("--work-root", type=Path, required=True)
    p.add_argument("--skill", default="move_can_pot_d885e5")
    p.add_argument("--seeds", nargs="+", type=int, default=[100001])
    p.add_argument("--assets", type=Path)
    p = sub.add_parser("worker")
    p.add_argument("--work-root", type=Path, required=True)
    p.add_argument("--clip-path", type=Path, required=True)
    p.add_argument("--device-uuid", required=True)
    p.add_argument("--operation", choices=["materialize", "episode"], required=True)
    p.add_argument("--seed", type=int, required=True)
    args = parser.parse_args()
    (prepare if args.command == "prepare" else worker)(args)


if __name__ == "__main__":
    main()
