import argparse
import hashlib
import json
import math
import tarfile
from collections import Counter
from datetime import datetime
from pathlib import Path


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    bundle = args.bundle.resolve()
    extracted = bundle / "extracted"
    manifest = load(bundle / "manifest.json")
    checks, evidence = [], []

    def check(name, actual, expected=True):
        checks.append(dict(name=name, passed=actual == expected, actual=actual, expected=expected))

    archive_path = bundle / (bundle.name + ".tar.gz")
    check("archive_sha", sha(archive_path.read_bytes()), manifest["sha256"])
    check("archive_size", archive_path.stat().st_size, manifest["bytes"])
    with tarfile.open(archive_path) as archive:
        check(
            "archive_manifest_paths",
            sorted(archive.getnames()),
            sorted(row["path"] for row in manifest["files"]),
        )
        for item in manifest["files"]:
            local = (extracted / item["path"]).read_bytes()
            archived = archive.extractfile(item["path"]).read()
            ok = sha(local) == item["sha256"] and local == archived and len(local) == item["bytes"]
            evidence.append(dict(path=item["path"], sha256=sha(local), verified=ok))
    check("all_manifest_files", all(item["verified"] for item in evidence))
    episodes, observations = [], []
    fingerprints, layouts = {}, {}
    for branch in ("F", "R"):
        campaign = extracted / (branch + "_pilot/campaign")
        ledger_path = campaign / "results/episodes.jsonl"
        ledger_lines = [line for line in ledger_path.read_bytes().splitlines() if line.strip()]
        previous = None
        for raw in ledger_lines:
            episode = json.loads(raw)
            check(episode["episode_id"] + ":chain", episode["chain_prev"], previous)
            previous = sha(raw)
            directory = campaign / "evidence" / episode["episode_id"]
            check(
                episode["episode_id"] + ":evidence_row", load(directory / "episode.json"), episode
            )
            calls = rows(directory / "calls.jsonl") if (directory / "calls.jsonl").is_file() else []
            check(episode["episode_id"] + ":call_count", len(calls), episode["primitive_calls"])
            check(
                episode["episode_id"] + ":call_indices",
                [row["i"] for row in calls],
                list(range(len(calls))),
            )
            steps = [call["sim_steps"] for call in calls]
            check(episode["episode_id"] + ":monotonic_steps", steps == sorted(steps))
            check(episode["episode_id"] + ":decisions", episode["decisions"], 0)
            if not episode["infra_failure"]:
                check(episode["episode_id"] + ":layout_replay", episode["layout_replay_match"])
                check(episode["episode_id"] + ":official_result", episode["official_success"])
                check(
                    episode["episode_id"] + ":sim_time",
                    math.isclose(steps[-1] * 0.004, episode["sim_seconds"], abs_tol=1e-5),
                )
                elapsed = (
                    datetime.fromisoformat(episode["finished_at"])
                    - datetime.fromisoformat(episode["started_at"])
                ).total_seconds()
                check(
                    episode["episode_id"] + ":wall_time",
                    abs(elapsed - episode["remote_wall_seconds"]) < 0.002,
                )
                atoms = rows(directory / "atoms.jsonl")
                entered = {row["n"]: row for row in atoms if row["marker"] == "enter"}
                exited = {row["n"]: row for row in atoms if row["marker"] == "exit"}
                check(episode["episode_id"] + ":atoms_balanced", sorted(entered), sorted(exited))
                check(
                    episode["episode_id"] + ":atom_count",
                    len(entered),
                    episode["atom_segments_total"],
                )
                for index, row in enumerate(calls):
                    if row["method"] != "observe":
                        continue
                    for role_name, candidate in row["result"].get("roles", {}).items():
                        observations.append(
                            dict(
                                branch=branch,
                                seed=episode["seed"],
                                call_index=index,
                                sim_steps=row["sim_steps"],
                                role=role_name,
                                candidate=candidate,
                                is_can_conflicts_with_role=bool(
                                    candidate.get("is_can", 0) > 0.5 and role_name != "can"
                                ),
                            )
                        )
            else:
                check(episode["episode_id"] + ":infra_has_no_calls", len(calls), 0)
                check(
                    episode["episode_id"] + ":infra_no_official_score",
                    episode["official_success"],
                    None,
                )
            episodes.append(
                dict(
                    branch=branch,
                    seed=episode["seed"],
                    episode_id=episode["episode_id"],
                    infra_failure=episode["infra_failure"],
                    official_success=episode["official_success"],
                    self_report=episode["self_report"],
                    calls=len(calls),
                    methods=dict(Counter(call["method"] for call in calls)),
                    sim_steps=steps[-1] if steps else 0,
                    simulation_seconds=episode["sim_seconds"],
                    settle_seconds=episode["settle_seconds"],
                    remote_wall_seconds=episode["remote_wall_seconds"],
                    layout_sha256=episode["layout_sha256"],
                    package_sha256=episode["package_sha256"],
                )
            )
        for seed in (100001, 100003):
            fingerprints[branch, seed] = load(
                extracted / f"{branch}_pilot/execution_environment_episode_{seed}.json"
            )
            layouts[branch, seed] = load(campaign / f"splits/{seed}.json")
    fingerprint_keys = (
        "gpu",
        "driver",
        "torch",
        "torch_cuda",
        "curobo_lib_sha256",
        "python",
        "denoiser",
        "device_uuid",
        "clip_sha256",
    )
    for seed in (100001, 100003):
        check(
            f"{seed}:layout_geometry_same",
            layouts["F", seed]["layout"],
            layouts["R", seed]["layout"],
        )
        check(
            f"{seed}:layout_hash_same",
            layouts["F", seed]["layout_sha256"],
            layouts["R", seed]["layout_sha256"],
        )
        for key in fingerprint_keys:
            check(
                f"{seed}:fingerprint:{key}",
                fingerprints["F", seed][key],
                fingerprints["R", seed][key],
            )
    materialize = rows(extracted / "F_pilot/campaign/logs/materialize_failures.jsonl")
    invalid = [item for item in materialize if item["seed"] == 100002]
    check("invalid_100002_preserved", len(invalid), 1)
    check("invalid_100002_distractor", invalid[0]["cause"], "distractor")
    terminal = [
        item
        for item in observations
        if item["branch"] == "R"
        and item["sim_steps"] > 0
        and item["candidate"].get("is_can", 0) > 0.5
    ]
    check("one_terminal_is_can_candidate", len(terminal), 1)
    if terminal:
        item = terminal[0]
        check("terminal_identity_fields_conflict", item["is_can_conflicts_with_role"])
        check(
            "terminal_shape_gate_rejects",
            abs(item["candidate"]["height"] - 0.115) > 0.025
            or not 0.028 <= item["candidate"]["radius"] <= 0.062,
        )
    prototype = next(item for item in episodes if item["branch"] == "R" and item["seed"] == 100001)
    check("unknown_preserved", prototype["self_report"]["partial_evidence"]["state"], "unknown")
    policy_log = rows(
        extracted
        / "R_pilot/campaign/evidence/R__fallback__reproduction__100001__a1/matched_policy.jsonl"
    )
    check("no_repair_triggered", sum(item["kind"] == "local_repair" for item in policy_log), 0)
    check("physical_policy_episodes", sum(not item["infra_failure"] for item in episodes), 3)
    check("infrastructure_attempts", sum(item["infra_failure"] for item in episodes), 1)
    pair = [item for item in episodes if item["seed"] == 100001]
    frozen = args.project / "external/repro_sources/B_CompileOnce/frozen_skills/move_can_pot_d885e5"
    frozen_manifest = load(frozen / "MANIFEST.json")
    frozen_checks = {
        name: sha((frozen / name).read_bytes()) == expected
        for name, expected in frozen_manifest["files"].items()
    }
    check("local_original_frozen_manifest", all(frozen_checks.values()))
    report = dict(
        scope="B_independent_audit_of_actual_robot_pilot_not_new_policy_episodes",
        checks=checks,
        all_checks_passed=all(item["passed"] for item in checks),
        bundle_files=evidence,
        episodes=episodes,
        observations=observations,
        denominator=dict(
            planned_seeds=[100001, 100002, 100003],
            branches=["F", "R"],
            planned_branch_seed_cells=6,
            valid_materialized_seeds=2,
            invalid_layout_seeds=[100002],
            physical_policy_episodes=3,
            official_successes_among_executed=3,
            infra_attempts=1,
            full_matched_pairs=1,
            R_project_acceptance_pass=0,
            R_project_acceptance_unknown=1,
            unknown_kept_in_executed_R_acceptance_denominator=True,
        ),
        wall_pair=dict(
            seed=100001,
            F=pair[0]["remote_wall_seconds"],
            R=pair[1]["remote_wall_seconds"],
            ratio=pair[1]["remote_wall_seconds"] / pair[0]["remote_wall_seconds"],
            causal_speedup_proven=False,
        ),
        frozen_original_local_checks=frozen_checks,
        completed_checks_do_not_prove=[
            "No independent terminal object identity truth in this package",
            "No executed remote skill/runtime source bytes in snapshot; "
            "fingerprints report a check but cannot independently rehash remote bytes",
            "No randomization or warmed repeated pairs; wall ratio not a causal speedup",
            "No online language-model decisions; CLIP image encoder still executed",
            "No recovery-triggered episode, no long-horizon benchmark, no five-paper reproduction",
            "Official success does not imply project acceptance; unknown remains in denominator",
        ],
    )
    (args.out / "review.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                key: report[key]
                for key in ("scope", "all_checks_passed", "denominator", "wall_pair")
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
