"""Measure saved real runs, keeping planner and delegated usage separate."""

import collections
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main():
    reports = []
    for directory in sorted((ROOT / "runs").iterdir()):
        if (
            not directory.name.startswith(("planner_", "episode_"))
            or not (directory / "result.json").exists()
        ):
            continue
        result = json.loads((directory / "result.json").read_text(encoding="utf-8"))
        calls = [
            json.loads(line)
            for line in (directory / "calls.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        names = collections.Counter(c["tool"] for c in calls)
        latencies = collections.defaultdict(float)
        signatures = collections.Counter()
        frame = 0
        for call in calls:
            latencies[call["tool"]] += call.get("elapsed_s") or 0
            if call.get("stateful"):
                frame += 1
            else:
                signatures[(frame, call["tool"], json.dumps(call["kwargs"], sort_keys=True))] += 1
        repeated = sum(max(0, n - 1) for n in signatures.values())
        gen = result.get("generation", {})
        visual = collections.Counter()
        worker_usage = collections.Counter()
        worker_requests, appearance_requests = 0, 0
        for path in directory.glob("delegations/**/openai_events.jsonl"):
            for line in path.read_text(encoding="utf-8").splitlines():
                event = json.loads(line)
                if (
                    event.get("kind") == "assistant"
                    or event.get("event") == "assistant"
                    or event.get("type") == "assistant"
                ):
                    worker_usage.update(event.get("usage", {}))
                    worker_requests += 1
        for path in directory.glob("delegations/**/appearance/*.json"):
            event = json.loads(path.read_text(encoding="utf-8"))
            usage = event.get("usage", {})
            worker_usage.update(
                prompt=usage.get("prompt_tokens", 0),
                completion=usage.get("completion_tokens", 0),
                cached=(usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0),
            )
            appearance_requests += 1
        events = directory / "codex_events.jsonl"
        if events.exists():
            for line in events.read_text(encoding="utf-8").splitlines():
                event = json.loads(line)

                def visit(value, visual=visual):
                    if isinstance(value, dict):
                        kind = value.get("type")
                        if kind in ("image", "input_image", "image_url"):
                            visual[kind] += 1
                        for item in value.values():
                            visit(item)
                    elif isinstance(value, list):
                        for item in value:
                            visit(item)

                visit(event)
        reports.append(
            dict(
                run=directory.name,
                suite=result.get("suite"),
                task=result.get("task"),
                seed=result.get("seed"),
                success=result.get("environment_success"),
                status=result.get("status"),
                env_steps=result.get("env_steps"),
                policy_wall_s=result.get("policy_wall_s"),
                prompt_chars=result.get("prompt", {}).get("chars"),
                planner_input_tokens=gen.get("input_tokens"),
                planner_cached_input_tokens=gen.get("cached_input_tokens"),
                planner_uncached_input_tokens=(gen.get("input_tokens") or 0)
                - (gen.get("cached_input_tokens") or 0),
                planner_output_tokens=gen.get("output_tokens"),
                planner_total_tokens=gen.get("total_tokens"),
                calls_by_tool=dict(names),
                seconds_by_tool=dict(latencies),
                repeated_identical_reads_without_stateful_call=repeated,
                recorded_state_frames=len(
                    json.loads((directory / "states.json").read_text(encoding="utf-8"))["steps"]
                ),
                initial_image_count=len(result.get("prompt", {}).get("images", [])),
                coder_delegations=result.get("delegations", []),
                image_blocks_in_events=dict(visual),
                worker_usage_from_events=dict(worker_usage),
                worker_responses=worker_requests,
                appearance_audits=appearance_requests,
                initial_image_sha256=hashlib.sha256(
                    (directory / "card/agentview_high.png").read_bytes()
                ).hexdigest(),
            )
        )
    dest = ROOT / "deployment/coder4b/pipeline_audit.json"
    dest.write_text(
        json.dumps(
            {
                "scope": (
                    "Historical same-task deployment runs; no 4B, not a controlled benchmark. "
                    "Image blocks are event artifacts, not provider image-token attribution."
                ),
                "runs": reports,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(dest)
    for r in reports:
        print(
            json.dumps(
                {
                    k: r[k]
                    for k in (
                        "run",
                        "planner_input_tokens",
                        "planner_cached_input_tokens",
                        "planner_uncached_input_tokens",
                        "planner_output_tokens",
                        "calls_by_tool",
                        "seconds_by_tool",
                        "repeated_identical_reads_without_stateful_call",
                    )
                },
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    main()
