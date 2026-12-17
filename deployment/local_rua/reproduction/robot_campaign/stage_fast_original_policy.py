import hashlib
import json
import shlex
from datetime import datetime, timedelta, timezone
from pathlib import Path

from remote_access import REMOTE_CODE, node_connection, run


def main():
    source = Path(__file__).resolve().parent
    project = source.parents[3]
    delivery = project / "runs/A_robot_campaign_20261212_v1/fast_original_policy_delivery_v1"
    delivery.mkdir(exist_ok=False)
    harness = project / "external/repro_sources/B_FastRUA_20261212_293c7e17_v3/harness"
    files = [
        p
        for directory in ["src", "prompts", "config"]
        for p in (harness / directory).rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    ]
    implementation = [source / "fast_original_policy.py", source / "fast_libero_python.sh"]
    plan = dict(
        scope="exact_Fast4B_original_harness_LIBERO_no_SAM3_ablation",
        frozen_at_shanghai=datetime.now(timezone(timedelta(hours=8))).isoformat(),
        model="Haodong082399/Fast-RUA-4B-SFT",
        weight_sha256="9df2b14eab3608b60ad6dbdf07471ec4c2b64304561edd988aeeeb713123aab2",
        official_revision="293c7e176f8a47f36b50f72e4087414dc01a9fe3",
        device_uuid="GPU-b258a8a5-6a34-8eaf-a019-ffc72a6a5068",
        cases=[
            dict(task="libero_spatial_swap_t0", seed=20),
            dict(task="libero_goal_swap_t0", seed=20),
        ],
        settings=dict(
            api="openai",
            api_base="http://127.0.0.1:19321/v1",
            api_key_file="",
            model="Haodong082399/Fast-RUA-4B-SFT",
            responses="false",
            stream="false",
            reasoning_effort="",
            sam3_url="",
            depth="true",
            max_turns=40,
            budget_s=7200,
            images_max=20,
            images_low=14,
            max_tokens=8192,
            skills="false",
        ),
        implementation_sha256={
            p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in implementation
        },
        official_files_sha256={
            p.relative_to(harness).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in files
        },
        deviations=[
            "no_SAM3_find_and_measure_unavailable",
            "BF16_SDPA_not_paper_DFlash",
            "local_service_24000_input_token_guard",
            "isolated_compatible_sim_environment",
        ],
        paper_full_benchmark_reproduced=False,
        shared_executor_finished_before_using_same_model=True,
        source_or_setting_tuning_after_outcome=False,
    )
    plan_path = delivery / "fast_original_policy_plan.json"
    plan_path.write_text(json.dumps(plan, indent=2), encoding="utf-8")
    for path in implementation:
        (delivery / path.name).write_bytes(path.read_bytes())
    with node_connection("207") as client:
        with client.open_sftp() as sftp:
            for path in [*implementation, plan_path]:
                target = REMOTE_CODE + "/" + path.name
                sftp.put(str(path), target)
                with sftp.open(target, "rb") as handle:
                    if (
                        hashlib.sha256(handle.read()).hexdigest()
                        != hashlib.sha256(path.read_bytes()).hexdigest()
                    ):
                        raise ValueError("upload_sha_mismatch:" + path.name)
        command = "tmux new-session -d -s rua-fast-original-20261212 " + shlex.quote(
            "/mnt/conda/wangxiaoyu/rua/coder-env/bin/python "
            + REMOTE_CODE
            + "/fast_original_policy.py > "
            + REMOTE_CODE
            + "/overnight_20261212/fast_original_policy_v1.log 2>&1"
        )
        result = run(client, command)
    (delivery / "stage_receipt.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(dict(delivery=str(delivery), launch=result)))
    if result["returncode"]:
        raise RuntimeError("original_policy_launch_failed")


if __name__ == "__main__":
    main()
