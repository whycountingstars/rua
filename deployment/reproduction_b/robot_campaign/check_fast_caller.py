import argparse
import json
import sys
from pathlib import Path
from types import SimpleNamespace

from fast_caller_entry import MODEL, FastBroker


class Response:
    def __init__(self, value, *, finish="tool_calls", model=MODEL, tool="execute_plan"):
        self.value, self.model, self.finish = value, model, finish
        self.choices = [
            SimpleNamespace(
                finish_reason=finish,
                message=SimpleNamespace(
                    tool_calls=[
                        SimpleNamespace(function=SimpleNamespace(name=tool, arguments=value))
                    ],
                    content=None,
                ),
            )
        ]

    def model_dump(self, **kwargs):
        return dict(
            model=self.model,
            usage=dict(prompt_tokens=30, completion_tokens=12),
            choices=[dict(finish_reason=self.finish, raw_arguments=self.value)],
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str((args.source / "runtime").resolve()))
    import common
    import validate

    limits = dict(plan_steps_max=6, args_bytes=2000, args_depth=4)
    atoms = ["grasp_can", "place_can", "release_and_retreat"]
    valid = dict(
        note="Use the released skill",
        plan=[dict(type="call", atom="grasp_can", args={})],
        finish_after_plan=False,
        abort=False,
    )
    invalid_atom = dict(valid, plan=[dict(type="call", atom="unreleased_skill", args={})])
    samples = [
        ("valid", Response(json.dumps(valid)), True),
        ("unknown_atom", Response(json.dumps(invalid_atom)), False),
        ("unknown_tool", Response(json.dumps(valid), tool="arbitrary_motion"), False),
        ("truncated", Response(json.dumps(valid), finish="length"), False),
        ("malformed", Response("{not JSON"), False),
    ]
    checks = []
    for label, response, expected in samples:
        requests = []

        def create(response=response, requests=requests, **request):
            requests.append(request)
            return response

        client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        broker = FastBroker(args.out / label, "S_test", limits, client)
        context = dict(
            atoms=atoms,
            history=[],
            task_spec=dict(instruction="Move the can"),
            skill_md="Frozen manual",
        )
        result = broker.decide(context, "frozen-context-SHA", 0)
        decision = json.loads(result["raw_response"])
        errors = validate.validate_decision(decision, atoms, limits)
        checks.append(
            dict(
                case=label,
                passed=(not errors) == expected,
                validation_errors=errors,
                model=result["model"],
                usage_recorded=result["input_tokens"] == 30 and result["output_tokens"] == 12,
                context_hash_preserved=result["context_sha256"] == "frozen-context-SHA",
                cost_kept_unknown=result["cost_usd"] is None,
                no_hidden_retry=len(requests) == 1,
            )
        )
    for label, response in (("wrong_model", Response(json.dumps(valid), model="old-PyRUA")),):
        client = SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(create=lambda response=response, **request: response)
            )
        )
        broker = FastBroker(args.out / label, "S_test", limits, client)
        try:
            broker.decide(context, "frozen-context-SHA", 0)
        except common.InfraFailure:
            checks.append(dict(case=label, passed=True))
        else:
            checks.append(dict(case=label, passed=False))
    report = dict(
        scope="CPU_real_native_decision_validator_and_broker_test_no_model_or_robot",
        checks=checks,
        all_passed=all(
            item["passed"]
            and item.get("usage_recorded", True)
            and item.get("context_hash_preserved", True)
            and item.get("cost_kept_unknown", True)
            and item.get("no_hidden_retry", True)
            for item in checks
        ),
        model_loaded=False,
        robot_run=False,
    )
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
