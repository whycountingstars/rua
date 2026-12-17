import ast
import inspect
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "deployment/coder4b")]
from protocol import parse_reply  # noqa: E402

from pyrualean.libero import LiberoRobot  # noqa: E402


def audit(result, tools):
    message, reason = parse_reply(result["selection"], tools, truncated=result["output_limit_hit"])
    calls = []
    for call in message.get("tool_calls", []):
        args = json.loads(call["function"]["arguments"])
        if call["function"]["name"] != "python":
            continue
        tree = ast.parse(args["code"])
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            if not isinstance(node.func.value, ast.Name) or node.func.value.id != "robo":
                continue
            name = node.func.attr
            signature = inspect.signature(getattr(LiberoRobot, name))
            keys = [kw.arg for kw in node.keywords]
            unsupported = [k for k in keys if k not in signature.parameters]
            calls.append(
                dict(
                    method=name,
                    keywords=keys,
                    unsupported_keywords=unsupported,
                    unavailable_in_this_experiment=name == "segment",
                )
            )
    return dict(
        protocol_finish_reason=reason,
        calls=calls,
        code_executed=False,
        selected_pixel_provided="row, col = 450, 430" in result["selection"],
    )


def main():
    import gzip

    bundle = json.loads(
        gzip.decompress((ROOT / "runs/B2_plan_20261203/historical_prompt.json.gz").read_bytes())
    )
    source = ROOT / "runs/B2_coder_context_20261203_r3_final"
    output = {}
    for condition in ("original_text", "localization_text"):
        output[condition] = audit(
            json.loads((source / (condition + ".json")).read_text()), bundle["tools"]
        )
    path = ROOT / "runs/B2_plan_20261203/historical_prompt_audit.json"
    with path.open("x") as stream:
        stream.write(json.dumps(output, indent=2))
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
