import argparse
import hashlib
import importlib.util
import json
from pathlib import Path

from jinja2 import Environment


def load_service(path):
    spec = importlib.util.spec_from_file_location("B_readonly_A_fast_service", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--service", type=Path, required=True)
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    service = load_service(args.service)
    tool = dict(
        type="function",
        function=dict(
            name="execute_plan",
            parameters=dict(
                type="object",
                properties=dict(
                    note=dict(type="string"),
                    plan=dict(type="array"),
                    finish_after_plan=dict(type="boolean"),
                    abort=dict(type="boolean"),
                ),
                required=["note", "plan", "finish_after_plan", "abort"],
                additionalProperties=False,
            ),
        ),
    )
    template = Environment().from_string(args.template.read_text(encoding="utf-8"))

    def native(values):
        rendered = template.render(
            messages=[
                dict(role="user", content="test"),
                dict(
                    role="assistant",
                    content="",
                    tool_calls=[dict(function=dict(name="execute_plan", arguments=values))],
                ),
            ],
            tools=[tool],
            enable_thinking=False,
            add_generation_prompt=False,
        )
        start = rendered.rindex("<tool_call>")
        return rendered[start : rendered.index("</tool_call>", start) + len("</tool_call>")]

    values = dict(
        note="place object",
        plan=[dict(type="call", atom="place", args=dict(object="hamburg"))],
        finish_after_plan=True,
        abort=False,
    )
    good = native(values)
    cases = [
        ("official_template_roundtrip", good, values, True),
        ("allowed_prefix_reasoning", "I will place it.\n" + good, values, True),
        (
            "multiline_string",
            native(dict(values, note="line one\nline two")),
            dict(values, note="line one\nline two"),
            True,
        ),
        (
            "string_whitespace_preservation",
            native(dict(values, note="  significant  ")),
            dict(values, note="  significant  "),
            True,
        ),
        (
            "unknown_function",
            good.replace("function=execute_plan", "function=unknown"),
            None,
            False,
        ),
        ("unknown_parameter", good.replace("parameter=note", "parameter=unknown"), None, False),
        (
            "duplicate_parameter",
            good.replace("</function>", "<parameter=note>duplicate</parameter>\n</function>"),
            None,
            False,
        ),
        ("invalid_JSON_array", good.replace('[{"args"', '[BROKEN{"args"'), None, False),
        ("incomplete_envelope", good[: -len("</tool_call>")], None, False),
        ("forbidden_suffix_text", good + "\nNow execute this.", None, False),
        (
            "complete_plus_truncated_second_call",
            good + "\n<tool_call><function=execute_plan><parameter=plan>[",
            None,
            False,
        ),
        ("stray_closing_tag", good + "\n</tool_call>", None, False),
    ]
    results = []
    for name, text, expected, accept in cases:
        calls, status = service.native_tool_calls(text, [tool])
        decoded = json.loads(calls[0]["function"]["arguments"]) if len(calls) == 1 else None
        passed = bool(calls) == accept and (not accept or decoded == expected)
        results.append(
            dict(
                name=name,
                expected_accepted=accept,
                actual_accepted=bool(calls),
                expected=expected,
                actual=decoded,
                parser_status=status,
                passed=passed,
                raw=text,
            )
        )
    output = dict(
        service_sha256=hashlib.sha256(args.service.read_bytes()).hexdigest(),
        template_sha256=hashlib.sha256(args.template.read_bytes()).hexdigest(),
        scope="CPU_original_Jinja_and_A_parser_no_model_execution",
        checks=results,
        matched=sum(item["passed"] for item in results),
        total=len(results),
        findings=[item["name"] for item in results if not item["passed"]],
    )
    (args.out / "review.json").write_text(
        json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({key: value for key, value in output.items() if key != "checks"}))


if __name__ == "__main__":
    main()
