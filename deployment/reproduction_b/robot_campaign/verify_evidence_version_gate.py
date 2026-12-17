import argparse
import copy
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from evidence_version_gate import EvidenceVersionGate, NoNewEvidence, VersionedAPI, candidate_runner


def response(content, finish="stop"):
    return SimpleNamespace(
        choices=[SimpleNamespace(finish_reason=finish, message=SimpleNamespace(content=content))]
    )


class Client:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []
        self.chat = self
        self.completions = self

    def with_options(self, **options):
        assert options == {"max_retries": 0}
        return self

    def create(self, **request):
        self.calls.append(copy.deepcopy(request))
        value = self.replies.pop(0)
        if isinstance(value, Exception):
            raise value
        return value


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--episodes", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(args.source.resolve()))
    from logiv.core.verification import Observation
    from logiv.perception import GPT4o

    checks, replays = [], []

    def check(name, value):
        checks.append(dict(name=name, passed=bool(value)))

    for episode in sorted(args.episodes.glob("L__fallback__reproduction__*")):
        directory = episode / "logiv_adapter/model_calls"
        requests = [
            json.loads(file.read_bytes()) for file in sorted(directory.glob("*.request.json"))
        ]
        if not requests:
            continue
        raw_responses = [
            json.loads(file.read_bytes()) for file in sorted(directory.glob("*.response.json"))
        ]
        replies = [response(row["choices"][0]["message"]["content"]) for row in raw_responses]
        client = Client(replies)
        first = requests[0]
        payload = json.loads(first["messages"][1]["content"][0]["text"])
        delegate = GPT4o(
            client,
            payload["predicates"],
            payload["objects"],
            model=first["model"],
            system_prompt=first["messages"][0]["content"],
        )
        gate = EvidenceVersionGate(args.out / episode.name)
        perception = gate.wrap(delegate)
        actions = [
            json.loads(line)
            for line in (episode / "logiv_adapter/bridge.jsonl").read_bytes().splitlines()
        ]
        executed = any(row["kind"] == "execute" for row in actions)
        stopped = None
        received = []
        for index, request in enumerate(requests):
            if executed and index == 1:
                gate.action_attempted("recorded_original_grasp")
            content = request["messages"][1]["content"]
            value = json.loads(content[0]["text"])
            atoms = tuple(tuple(query[1:-1].split()) for query in value["queries"])
            observation = Observation(
                images=tuple(row["image_url"]["url"] for row in content[1:]), robot=value["robot"]
            )
            try:
                received.append(perception.assess(observation, atoms))
            except NoNewEvidence:
                stopped = index
                break
        expected_calls = 2 if executed else 1
        check(
            episode.name + ":early_unresolved_stop",
            stopped == expected_calls and len(client.calls) == expected_calls and gate.blocked == 1,
        )
        check(episode.name + ":same_paid_requests", client.calls == requests[:expected_calls])
        check(
            episode.name + ":unknown_retained",
            any(value is None for value in received[-1].values()),
        )
        receipts = [
            json.loads(file.read_bytes()) for file in sorted(directory.glob("*.receipt.json"))
        ]
        suffix = receipts[expected_calls:]
        replays.append(
            dict(
                episode=episode.name,
                original_calls=len(requests),
                replay_model_calls=expected_calls,
                replay_termination="NO_NEW_EVIDENCE_UNRESOLVED",
                original_suffix_calls_not_replayed=len(suffix),
                original_suffix_wait_seconds=sum(row["wait_seconds"] for row in suffix),
                original_suffix_total_tokens=sum(row["usage"]["total_tokens"] for row in suffix),
                limitation="Recorded-prefix accounting only; not actual candidate robot savings",
            )
        )
    check("both_actual_original_episodes_exercised", len(replays) == 2)
    atom = (("visible", "can"),)

    def setup(values=None, raw=None):
        reply = response(raw if raw is not None else json.dumps({"facts": values or [None]}))
        client = Client([reply, reply, reply])
        gate = EvidenceVersionGate()
        perception = gate.wrap(GPT4o(client, {"visible": "visible"}, {"can": "can"}))
        observation = Observation(images=("data:image/png;base64,AA==",), robot={"arm": 1})
        return client, gate, perception, observation

    for change in ["image", "robot", "query", "description", "model", "epoch"]:
        client, gate, perception, observation = setup()
        perception.assess(observation, atom)
        next_atom = atom
        if change == "image":
            observation = Observation(images=("data:image/png;base64,AQ==",), robot={"arm": 1})
        elif change == "robot":
            observation = Observation(images=observation.images, robot={"arm": 2})
        elif change == "query":
            next_atom = (("visible", "pot"),)
        elif change == "description":
            perception.delegate.predicate_descriptions["visible"] = "actually visible"
        elif change == "model":
            perception.delegate.model = "changed_model"
        else:
            gate.action_attempted("wait")
        perception.assess(observation, next_atom)
        check("changed_" + change + "_allowed", len(client.calls) == 2 and gate.blocked == 0)
    for values in [[True], [False]]:
        client, gate, perception, observation = setup(values)
        first = perception.assess(observation, atom)
        second = perception.assess(observation, atom)
        check(
            "known_reply_not_suppressed_" + str(values),
            len(client.calls) == 2 and first == second == dict(zip(atom, values, strict=True)),
        )
    for raw in ["broken", '{"facts":[1]}', '{"facts":[null,null]}']:
        client, gate, perception, observation = setup(raw=raw)
        first = perception.assess(observation, atom)
        perception.assess(observation, atom)
        check("malformed_not_evidence_" + raw, len(client.calls) == 2 and first[atom[0]] is None)
    client, gate, perception, observation = setup()
    client.replies = [RuntimeError("fixture_network_error"), response('{"facts":[null]}')]
    try:
        perception.assess(observation, atom)
    except RuntimeError:
        pass
    perception.assess(observation, atom)
    check("transport_failure_does_not_close_gate", len(client.calls) == 2 and gate.blocked == 0)
    api = VersionedAPI(SimpleNamespace(move_pose=lambda *args: False, observe=lambda: {}), gate)
    before = gate.epoch
    api.observe()
    check("observe_does_not_invent_action_epoch", gate.epoch == before)
    api.move_pose("right", [])
    check(
        "failed_action_attempt_reopens_gate",
        gate.epoch == before + 1 and gate.unresolved_key is None,
    )
    import logiv_evidence_entry as entry

    work = args.out / "staged_fixture"
    campaign = work / "campaign"
    candidate = campaign / "candidates/F"
    candidate.mkdir(parents=True)
    (candidate / "skills.py").write_text("synthetic_fixture_only=True\n", encoding="utf-8")
    (campaign / "campaign.json").write_text(
        json.dumps(
            dict(
                campaign_id="synthetic_no_robot",
                reproduction_scope=(
                    "released_frozen_skill_F_new_robot_episodes_environment_repro_not_paper_score"
                ),
            )
        ),
        encoding="utf-8",
    )
    config = entry.stage(work, args.source)
    check(
        "staging_separate_LV_same_skill_bytes",
        config["reproduction_scope"] == entry.SCOPE
        and (candidate / "skills.py").read_bytes()
        == (campaign / "candidates/LV/skills.py").read_bytes(),
    )
    for name in ["FD", "VAL"]:
        (work / name).write_text("fixture_no_execution", encoding="utf-8")
    invoked = []
    argv = [
        "audit",
        "--work-root",
        str(work),
        "--logiv-source",
        str(args.source),
        "--clip-path",
        str(work / "unused_clip"),
        "--device-uuid",
        "CPU_FIXTURE",
        "--seed",
        "701",
        "--downward",
        str(work / "FD"),
        "--val",
        str(work / "VAL"),
    ]
    with (
        patch.dict("os.environ", {"OPENAI_API_KEY": "fixture"}),
        patch.object(sys, "argv", argv),
        patch.object(entry.logiv_entry, "worker", lambda value: invoked.append(value.candidate)),
        patch.object(entry.logiv_entry, "run_with_api"),
    ):
        entry.main()
    check("entry_validates_then_routes_LV_no_worker_execution", invoked == ["LV"])
    config["adapter_manifest"]["files"]["evidence_version_gate.py"] = "0" * 64
    (campaign / "campaign.json").write_text(json.dumps(config), encoding="utf-8")
    invoked.clear()
    error = None
    with (
        patch.dict("os.environ", {"OPENAI_API_KEY": "fixture"}),
        patch.object(sys, "argv", argv),
        patch.object(entry.logiv_entry, "worker", lambda value: invoked.append(value.candidate)),
    ):
        try:
            entry.main()
        except ValueError as exc:
            error = str(exc)
    check(
        "changed_candidate_rejected_before_worker",
        not invoked and error == "candidate_adapter_changed:evidence_version_gate.py",
    )
    (campaign / "evidence").mkdir()
    (campaign / "evidence/old_result.json").write_text("{}", encoding="utf-8")
    try:
        entry.stage(work, args.source)
        rejected = False
    except ValueError as exc:
        rejected = str(exc) == "candidate_requires_new_empty_campaign_not_old_results"
    check("old_result_relabeling_rejected", rejected)

    def stopped(*args):
        raise NoNewEvidence("fixture")

    client, gate, perception, observation = setup()
    target = args.out / "termination"
    target.mkdir()
    result = candidate_runner(stopped)(
        None, {}, None, perception.delegate, None, None, None, target
    )
    check(
        "duplicate_termination_never_passes",
        result["status"] == "failed"
        and result["completion_acceptance"] == "unknown"
        and result["failure_code"] == "NO_NEW_EVIDENCE_UNRESOLVED",
    )
    report = dict(
        scope="CPU_original_GPT4o_request_builder_recorded_replies_no_new_API_or_robot",
        checks=checks,
        all_checks_passed=all(row["passed"] for row in checks),
        recorded_prefix_replays=replays,
        limits=[
            "Stops earlier with unknown; does not improve task success in these replays",
            "One duplicate observation already paid before stop; no observation cache",
            "No sensor-feedback integration; limited to original shared adapter feedback={}",
        ],
    )
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(dict(checks=len(checks), passed=report["all_checks_passed"], replays=replays)))


if __name__ == "__main__":
    main()
