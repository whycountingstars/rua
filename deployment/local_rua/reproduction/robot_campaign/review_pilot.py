import hashlib
import json
import tarfile
from pathlib import Path

ROOT = Path(__file__).absolute().parents[4]
OUT = ROOT / "runs/A_robot_campaign_20261211_v1"


def main():
    directory = OUT / "pilot_final_v3"
    manifest = json.loads((directory / "manifest.json").read_bytes())
    archive = directory / "pilot_final_v3.tar.gz"
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == manifest["sha256"]
    with tarfile.open(archive) as handle:
        for row in manifest["files"]:
            assert (
                hashlib.sha256(handle.extractfile(row["path"]).read()).hexdigest() == row["sha256"]
            )
        destination = directory / "extracted"
        destination.mkdir(exist_ok=True)
        for member in handle.getmembers():
            target = (destination / member.name).resolve()
            if not target.is_relative_to(destination.resolve()) or not member.isfile():
                raise ValueError("unsafe_evidence_member")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(handle.extractfile(member).read())
    branches = {}
    for branch in ["F", "R"]:
        campaign = destination / (branch + "_pilot/campaign")
        rows = [
            json.loads(line)
            for line in (campaign / "results/episodes.jsonl").read_text().splitlines()
        ]
        for row in rows:
            evidence = campaign / "evidence" / row["episode_id"]
            assert json.loads((evidence / "episode.json").read_bytes()) == row
            if row["infra_failure"]:
                assert row["primitive_calls"] == 0
                continue
            calls = [
                json.loads(line) for line in (evidence / "calls.jsonl").read_text().splitlines()
            ]
            assert len(calls) == row["primitive_calls"]
            assert [call["i"] for call in calls] == list(range(len(calls)))
            assert row["layout_replay_match"] is True
            assert row["decisions"] == 0
        valid = [row for row in rows if not row["infra_failure"]]
        branches[branch] = dict(
            rows=rows,
            executed=len(valid),
            successful=sum(row["success"] for row in valid),
            infra_attempts=sum(row["infra_failure"] for row in rows),
        )
    f = next(row for row in branches["F"]["rows"] if row["seed"] == 100001)
    r = next(row for row in branches["R"]["rows"] if row["seed"] == 100001)
    assert f["layout_sha256"] == r["layout_sha256"]
    fingerprints = [
        json.loads(
            (
                destination / (branch + "_pilot") / "execution_environment_episode_100001.json"
            ).read_bytes()
        )
        for branch in ["F", "R"]
    ]
    for key in [
        "gpu",
        "driver",
        "torch",
        "torch_cuda",
        "curobo_lib_sha256",
        "python",
        "denoiser",
        "device_uuid",
        "clip_sha256",
    ]:
        assert fingerprints[0][key] == fingerprints[1][key], key
    report = dict(
        scope="single_task_reproduction_pilot_not_five_paper_benchmark",
        evidence_files_verified=len(manifest["files"]),
        branches=branches,
        paired_seed=100001,
        layout_and_environment_match=True,
        paired_primitive_calls=dict(
            F=f["primitive_calls"],
            R=r["primitive_calls"],
            extra=r["primitive_calls"] - f["primitive_calls"],
        ),
        paired_wall_seconds=dict(
            F=f["remote_wall_seconds"],
            R=r["remote_wall_seconds"],
            ratio=r["remote_wall_seconds"] / f["remote_wall_seconds"],
        ),
        runtime_order_randomized=False,
        wall_time_causal_speedup_claim_allowed=False,
        project_acceptance=r["self_report"],
        invalid_layout_seed=100002,
        invalid_layout_reason="official_UnStableError_distractor_086_woodenblock",
        pending_seed=100003,
        pending_reason="GPU_unavailable_before_R_actions_and_retry",
        new_policy_episodes=3,
        improvement_demonstrated=False,
        replay_video_completed=False,
        training_performed=False,
    )
    (OUT / "pilot_review.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {key: value for key, value in report.items() if key != "branches"},
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
