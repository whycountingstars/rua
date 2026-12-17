import argparse
import hashlib
import importlib.util
import json
import os
import sys
import time
from pathlib import Path
from unittest.mock import patch

import httpx
from jinja2 import Environment


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--delivery", type=Path, required=True)
    parser.add_argument("--plan-name", default="fast_original_policy_plan.json")
    parser.add_argument("--harness", type=Path, required=True)
    parser.add_argument("--service", type=Path, required=True)
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    plan = json.loads((args.delivery / args.plan_name).read_bytes())
    checks, findings = [], []

    def check(name, passed):
        checks.append(dict(name=name, passed=bool(passed)))

    for name, expected in plan["implementation_sha256"].items():
        check(
            "launcher:" + name,
            hashlib.sha256((args.delivery / name).read_bytes()).hexdigest() == expected,
        )
    for name, expected in plan["official_files_sha256"].items():
        check(
            "original_harness:" + name,
            hashlib.sha256((args.harness / name).read_bytes()).hexdigest() == expected,
        )
    sys.path.insert(0, str((args.harness / "src").resolve()))
    from rua_harness.benches.run import settings_for
    from rua_harness.runtime.episode import TOOLS
    from rua_harness.runtime.llm import Gateway

    settings = []
    with patch.dict(os.environ, {"OPENAI_API_KEY": "fixture_local_only"}, clear=True):
        for case in plan["cases"]:
            sets = [key + "=" + str(value) for key, value in plan["settings"].items()]
            value = settings_for(
                "libero", case["task"], str(args.harness / "config/benches.yml"), sets
            )
            settings.append(dict(task=case["task"], resolved=vars(value)))
            check(
                "resolved_official_budgets:" + case["task"],
                value.max_turns == 40 and value.budget_s == 7200 and value.max_tokens == 8192,
            )
            check(
                "resolved_route:" + case["task"],
                value.api == "openai"
                and not value.responses
                and not value.stream
                and not value.sam3_url
                and value.depth
                and value.model == plan["model"]
                and value.api_base == "http://127.0.0.1:19321/v1"
                and not value.script
                and not value.api_key_file,
            )
    spec = importlib.util.spec_from_file_location("B_readonly_fast_service", args.service)
    service = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(service)
    template = Environment().from_string(args.template.read_text("utf-8"))
    sent = []
    replies = []
    for name, values in [
        ("python", {"code": "  x = [1, 2]\nprint(x)\n"}),
        ("finish", {"status": "stuck", "summary": "No new evidence."}),
    ]:
        rendered = template.render(
            messages=[
                dict(role="user", content="fixture"),
                dict(
                    role="assistant",
                    content="",
                    tool_calls=[dict(function=dict(name=name, arguments=values))],
                ),
            ],
            tools=TOOLS,
            enable_thinking=False,
            add_generation_prompt=False,
        )
        start = rendered.rindex("<tool_call>")
        raw = rendered[start : rendered.index("</tool_call>", start) + len("</tool_call>")]
        calls, status = service.native_tool_calls(raw, TOOLS)
        check(
            "native_original_tool:" + name,
            len(calls) == 1 and json.loads(calls[0]["function"]["arguments"]) == values,
        )
        replies.append(
            dict(
                choices=[
                    dict(
                        message=dict(role="assistant", content=None, tool_calls=calls),
                        finish_reason="tool_calls",
                    )
                ],
                model=plan["model"],
                usage=dict(prompt_tokens=20, completion_tokens=10, total_tokens=30),
            )
        )
    gateway = Gateway(
        plan["settings"]["api_base"],
        "fixture",
        plan["model"],
        reasoning_effort="",
        max_tokens=8192,
        stream=False,
        retries=0,
    )

    def handle(request):
        body = json.loads(request.content)
        sent.append(body)
        check(
            "gateway_URL_" + str(len(sent)),
            str(request.url) == "http://127.0.0.1:19321/v1/chat/completions",
        )
        check(
            "gateway_service_contract_" + str(len(sent)),
            body["model"] == plan["model"]
            and not body.get("stream", False)
            and body["max_tokens"] == 8192,
        )
        return httpx.Response(200, json=replies[len(sent) - 1])

    gateway._http.close()
    gateway._http = httpx.Client(transport=httpx.MockTransport(handle))
    try:
        for name in ["python", "finish"]:
            reply = gateway.ask(
                [dict(role="user", content="fixture")], TOOLS, deadline=time.monotonic() + 10
            )
            check(
                "original_gateway_reads_service_reply:" + name,
                reply.calls[0]["function"]["name"] == name
                and reply.usage["prompt"] == 20
                and reply.usage["completion"] == 10
                and reply.attempts == 1,
            )
    finally:
        gateway.close()
    findings.extend(
        [
            dict(
                kind="target_dependency_probe_required",
                detail=(
                    "Original runtime.episode imports cv2 through vision.overlay. "
                    "Local default Python failed; project .venv real imports passed. "
                    "Remote coder-env needs its own policy dependency import receipt."
                ),
            ),
            dict(
                kind="outer_exit_is_not_native_success",
                detail=(
                    "Original benches.run returns0 after recorded error/failure except robolab. "
                    "Inspect result.json end/success/errors and actual model receipts."
                ),
            ),
            dict(
                kind="resolved_environment_settings",
                detail=(
                    "RUA_HARNESS_* may override script, api_proxy, timeouts. "
                    "Record actual Settings and prohibit script fallback for real model route."
                ),
            ),
            dict(
                kind="deployment_cap",
                detail=(
                    "24000 input guard, SDPA and missingSAM3 remain explicit ablations/caps. "
                    "Not complete original-paper results."
                ),
            ),
        ]
    )
    report = dict(
        scope="CPU_original_Settings_and_Gateway_MockTransport_official_native_template_no_network_model_sim",
        checks=checks,
        all_checks_passed=all(row["passed"] for row in checks),
        resolved_fixture_settings=settings,
        findings=findings,
        service_sha256=hashlib.sha256(args.service.read_bytes()).hexdigest(),
        requests=sent,
        limits=[
            "No remote dependency or device availability established",
            "No launcher prerequisites or robot execution run",
        ],
    )
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        json.dumps(dict(checks=len(checks), passed=report["all_checks_passed"], findings=findings))
    )


if __name__ == "__main__":
    main()
