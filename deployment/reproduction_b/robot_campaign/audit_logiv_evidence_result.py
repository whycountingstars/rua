import argparse
import hashlib
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_bytes())


def lines(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def canonical(request):
    return hashlib.sha256(
        json.dumps(
            request, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
    ).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--delivery", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    checks = []

    def check(name, value):
        checks.append(dict(name=name, passed=bool(value)))

    frozen = read(args.delivery / "delivery.json")["files_sha256"]
    for name, expected in frozen.items():
        check(
            "local_frozen_adapter:" + name,
            hashlib.sha256((args.delivery / name).read_bytes()).hexdigest() == expected,
        )
    roots = {
        "original": args.snapshot / "logiv_v1/worker/campaign",
        "candidate": args.snapshot / "logiv_evidence_v1/worker/campaign",
    }
    configs = {name: read(root / "campaign.json") for name, root in roots.items()}
    check(
        "candidate_bound_to_exact_delivery",
        configs["candidate"]["adapter_manifest"]["files"] == frozen,
    )
    check(
        "unchanged_original_LOGIV_source_bindings",
        configs["original"]["adapter_manifest"]["official_logiv_files"]
        == configs["candidate"]["adapter_manifest"]["official_logiv_files"],
    )
    cases = []
    for seed in (100001, 100003):
        variants = {}
        calls_by_arm = {}
        for name, root in roots.items():
            evidence = list((root / "evidence").glob(f"*__{seed}__a1"))
            check(f"one_attempt:{name}:{seed}", len(evidence) == 1)
            directory = evidence[0]
            episode = read(directory / "episode.json")
            events = lines(directory / "logiv_adapter/bridge.jsonl")
            assessments = [row for row in events if row["kind"] == "assessment"]
            calls = []
            for file in sorted((directory / "logiv_adapter/model_calls").glob("*.request.json")):
                prefix = file.name.removesuffix(".request.json")
                receipt = read(file.with_name(prefix + ".receipt.json"))
                response = read(file.with_name(prefix + ".response.json"))
                request = read(file)
                choice = response["choices"][0]
                check(
                    f"request_SHA:{name}:{seed}:{prefix}",
                    hashlib.sha256(file.read_bytes()).hexdigest() == receipt["request_sha256"],
                )
                check(f"usage:{name}:{seed}:{prefix}", response["usage"] == receipt["usage"])
                check(
                    f"model:{name}:{seed}:{prefix}",
                    request["model"] == "gpt-4o" and receipt["response_received"],
                )
                calls.append(
                    dict(
                        request_sha256=receipt["request_sha256"],
                        canonical_sha256=canonical(request),
                        usage=receipt["usage"],
                        wait_seconds=receipt["wait_seconds"],
                        facts=json.loads(choice["message"]["content"])["facts"],
                        finish_reason=choice["finish_reason"],
                    )
                )
            check(
                f"responses_match_assessments:{name}:{seed}",
                len(calls) == len(assessments)
                and all(
                    call["facts"] == assessment["values"]
                    for call, assessment in zip(calls, assessments, strict=True)
                ),
            )
            variants[name] = dict(
                native_success=episode["official_success"],
                infra_failure=episode["infra_failure"],
                layout_sha256=episode["layout_sha256"],
                self_report=episode["self_report"],
                primitive_calls=episode["primitive_calls"],
                remote_wall_seconds=episode["remote_wall_seconds"],
                model_calls=len(calls),
                totals={
                    key: sum(call["usage"][key] for call in calls)
                    for key in ("prompt_tokens", "completion_tokens", "total_tokens")
                },
                cached_prompt_tokens=sum(
                    call["usage"]["prompt_tokens_details"]["cached_tokens"] for call in calls
                ),
                model_wait_seconds=sum(call["wait_seconds"] for call in calls),
            )
            calls_by_arm[name] = calls
            if name == "candidate":
                gate = lines(directory / "logiv_adapter/evidence_version_gate/gate.jsonl")
                termination = read(
                    directory / "logiv_adapter/evidence_version_gate/termination.json"
                )
                paid = [row for row in gate if row["kind"] == "model_attempt"]
                blocked = [
                    row for row in gate if row["kind"] == "blocked_identical_unresolved_request"
                ]
                actions = [row for row in gate if row["kind"] == "physical_action_attempt"]
                physical = [
                    row
                    for row in lines(directory / "calls.jsonl")
                    if row["method"] in {"move_pose", "gripper", "wait"}
                ]
                check(
                    f"paid_gate_request_hashes:{seed}",
                    [row["request_sha256"] for row in paid]
                    == [row["canonical_sha256"] for row in calls],
                )
                check(
                    f"physical_action_epochs:{seed}",
                    [row["method"] for row in actions] == [row["method"] for row in physical]
                    and [row["epoch"] for row in actions] == list(range(1, len(actions) + 1)),
                )
                check(
                    f"one_blocked_same_request_and_epoch:{seed}",
                    len(blocked) == 1
                    and blocked[0]["request_sha256"] == paid[-1]["request_sha256"]
                    and blocked[0]["epoch"] == paid[-1]["epoch"],
                )
                check(
                    f"last_reply_valid_unknown:{seed}",
                    calls[-1]["finish_reason"] == "stop"
                    and any(value is None for value in calls[-1]["facts"])
                    and all(value is None or type(value) is bool for value in calls[-1]["facts"]),
                )
                observations = [row for row in events if row["kind"] == "observe"]
                check(
                    f"last_observed_robot_and_detection_unchanged:{seed}",
                    observations[-1]["robot"] == observations[-2]["robot"],
                )
                check(
                    f"explicit_unknown_not_pass:{seed}",
                    termination == episode["self_report"]
                    and termination["completion_acceptance"] == "unknown"
                    and termination["failure_code"] == "NO_NEW_EVIDENCE_UNRESOLVED"
                    and termination["status"] == "failed"
                    and episode["official_success"] is False
                    and not episode["infra_failure"],
                )
                variants[name]["gate"] = dict(events=gate, termination=termination)
        check(
            f"same_frozen_layout:{seed}",
            variants["original"]["layout_sha256"] == variants["candidate"]["layout_sha256"]
            and (roots["original"] / f"splits/{seed}.json").read_bytes()
            == (roots["candidate"] / f"splits/{seed}.json").read_bytes(),
        )
        candidate_calls = calls_by_arm["candidate"]
        cases.append(
            dict(
                seed=seed,
                variants=variants,
                candidate_requests_equal_original_prefix=[
                    a["request_sha256"] == b["request_sha256"]
                    for a, b in zip(candidate_calls, calls_by_arm["original"], strict=False)
                ],
                candidate_facts_equal_original_prefix=[
                    a["facts"] == b["facts"]
                    for a, b in zip(candidate_calls, calls_by_arm["original"], strict=False)
                ],
            )
        )
    totals = {}
    for name in roots:
        variants = [case["variants"][name] for case in cases]
        totals[name] = {
            key: sum(row[key] for row in variants)
            for key in (
                "primitive_calls",
                "remote_wall_seconds",
                "model_calls",
                "cached_prompt_tokens",
                "model_wait_seconds",
            )
        }
        totals[name].update(
            {
                key: sum(row["totals"][key] for row in variants)
                for key in ("prompt_tokens", "completion_tokens", "total_tokens")
            }
        )
        totals[name]["native_successes"] = sum(row["native_success"] is True for row in variants)
        totals[name]["planned_cases"] = len(cases)
    commands = read(args.snapshot / "logiv_evidence_v1/commands.json")
    check("all_candidate_commands_returned_zero", all(row["returncode"] == 0 for row in commands))
    report = dict(
        all_checks_passed=all(row["passed"] for row in checks),
        checks=checks,
        cases=cases,
        totals=totals,
        candidate_complete_child_seconds=sum(
            row["seconds"] for row in commands if row["label"].startswith("candidate_")
        ),
        candidate_prepare_and_stage_seconds=sum(
            row["seconds"] for row in commands if not row["label"].startswith("candidate_")
        ),
        qualified_success_speed_ratio=None,
        auditor_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        limitations=[
            "Two development layouts used for candidate design, no held-out confirmation",
            "Both arms have zero native successes; early unknown stop does not rescue tasks",
            "New model responses are stochastic; equal inputs do not imply equal facts",
            "Raw wait/wall differences include temporal service and caching effects",
            "Blocked request payload absent; exact hash is gate's own runtime evidence",
            "Remote adapter bytes absent; manifest and pre-worker SHA guards bind local delivery",
            "Original child timings absent; remote episode wall is not complete child execution",
        ],
    )
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        json.dumps(
            dict(
                passed=report["all_checks_passed"],
                checks=len(checks),
                totals=totals,
                candidate_complete_child_seconds=report["candidate_complete_child_seconds"],
            ),
            indent=2,
        )
    )
    if not report["all_checks_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
