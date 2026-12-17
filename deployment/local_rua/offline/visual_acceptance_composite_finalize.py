import argparse
import ast
import copy
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw
from visual_acceptance_binding import inspect_frame, save_json, sha256
from visual_acceptance_composite import rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    verification = dict(checks={}, sources={})
    source_names = (
        "visual_acceptance_binding.py",
        "visual_acceptance_binding_tests.py",
        "visual_acceptance_composite.py",
        "visual_acceptance_composite_finalize.py",
    )
    sources = [Path(__file__).with_name(name) for name in source_names]
    for name, command in (
        ("ruff", [sys.executable, "-m", "ruff", "check", *map(str, sources)]),
        ("format", [sys.executable, "-m", "ruff", "format", "--check", *map(str, sources)]),
        ("boundary_tests", [sys.executable, str(sources[1])]),
    ):
        result = subprocess.run(command, encoding="utf-8", text=True, capture_output=True)
        (args.out / f"{name}.log").write_text(result.stdout + result.stderr, encoding="utf-8")
        verification["checks"][name] = result.returncode == 0
        if result.returncode:
            raise RuntimeError(f"{name} failed")
    final = args.out / "source_final"
    final.mkdir()
    for source in sources:
        ast.parse(source.read_bytes())
        (final / source.name).write_bytes(source.read_bytes())
        verification["sources"][source.name] = sha256(source.read_bytes())
    plan = json.loads((args.data / "plan.json").read_bytes())
    verification["checks"]["source_files_unchanged"] = all(
        sha256(Path(path).read_bytes()) == digest for path, digest in plan["source_hashes"].items()
    )
    for name in ("visual_acceptance_binding.py", "visual_acceptance_composite.py"):
        original = args.data / name
        before = ast.parse(original.read_bytes())
        after = ast.parse(Path(__file__).with_name(name).read_bytes())
        original_functions = {
            node.name: ast.dump(node) for node in before.body if isinstance(node, ast.FunctionDef)
        }
        current_functions = {
            node.name: ast.dump(node) for node in after.body if isinstance(node, ast.FunctionDef)
        }
        verification["checks"][f"{name}_existing_functions_unchanged"] = all(
            current_functions.get(key) == value for key, value in original_functions.items()
        )
        verification[f"{name}_new_functions"] = sorted(
            set(current_functions) - set(original_functions)
        )
    probes, manifests, valid = [], [], 0
    for manifest in sorted(args.data.glob("*/inputs.jsonl")):
        inputs = rows(manifest)
        manifests.append(
            dict(file=str(manifest), sha256=sha256(manifest.read_bytes()), frames=len(inputs))
        )
        for row in inputs:
            response = inspect_frame(manifest.parent, row)
            if response["status"] != "valid":
                raise ValueError(response)
            valid += 1
        first, second = inputs[:2]
        for kind, changed, expected in (
            ("wrong_digest", {**first, "geometry_sha256": "0" * 64}, {}),
            ("swapped_geometry", {**first, "geometry": second["geometry"]}, {}),
            (
                "swapped_geometry_with_manifest_digest",
                {
                    **first,
                    "geometry": second["geometry"],
                    "geometry_sha256": second["geometry_sha256"],
                },
                {},
            ),
            ("wrong_request_sample", copy.deepcopy(first), {"expected_sample_id": "other"}),
            ("wrong_request_step", copy.deepcopy(first), {"expected_step": -1}),
            ("wrong_request_camera", copy.deepcopy(first), {"expected_camera": "wrist"}),
        ):
            response = inspect_frame(manifest.parent, changed, **expected)
            if response["status"] != "unknown":
                raise ValueError(f"probe accepted: {kind}")
            probes.append(dict(case=manifest.parent.name, probe=kind, **response))
    verification["bound_manifests"] = manifests
    verification["valid_frames"] = valid
    verification["rejected_probes_retained_unknown"] = len(probes)
    save_json(args.out / "rejection_probes.json", probes)
    records = rows(args.data / "evaluation_only/composite_checks.jsonl")
    selected = [
        next(
            row
            for row in records
            if row["sample_id"] == sample and row["target_id_evaluation_only"] == target
        )
        for sample, target in (
            ("single_direct_f00010", "white_yellow_mug_1"),
            ("single_direct_f00120", "white_yellow_mug_1"),
            ("multi_staged_f00095", "porcelain_mug_1"),
            ("multi_staged_f00125", "porcelain_mug_1"),
            ("multi_staged_f00265", "porcelain_mug_1"),
            ("multi_staged_f00267", "white_yellow_mug_1"),
        )
    ]
    canvas = Image.new("RGB", (960, 750), "#f4f4f4")
    for index, record in enumerate(selected):
        directory = args.data / record["case_id"]
        image = Image.open(directory / f"inputs/f{record['step']:05d}.png").convert("RGB")
        x, y = index % 3 * 320, index // 3 * 375
        canvas.paste(image.resize((320, 320)), (x, y + 55))
        draw = ImageDraw.Draw(canvas)
        draw.text((x + 3, y + 2), record["sample_id"], fill="black")
        draw.text((x + 3, y + 15), f"Target {record['target_id_evaluation_only']}", fill="black")
        draw.text(
            (x + 3, y + 28),
            f"GT diagnostic: {record['composite_diagnostic']['status']}; "
            f"relation: {record['native_relation_now']}",
            fill="black",
        )
        draw.text(
            (x + 3, y + 41),
            f"Visual proxy: {record['proxy_outputs']['parent_temporal']['status']}; "
            "full backend absent",
            fill="black",
        )
    canvas.save(args.out / "composite_counterexamples.jpg", quality=94)
    save_json(args.out / "counterexamples.json", selected)
    verification["checks"]["all_bound_frames_valid"] = valid == 174
    verification["checks"]["all_bad_requests_retained_unknown"] = len(probes) == 24
    verification["historical_preinference_geometry_binding_proven"] = False
    verification["full_visual_backend_available"] = False
    save_json(args.out / "verification.json", verification)
    (args.out / "index.html").write_text(
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>视觉验收复合评分</title>'
        "<h1>几何绑定与复合评分</h1><p>评分诊断：30正/189负/10未知；完整视觉后端尚未实现。</p>"
        "<p>历史几何是事后封存，不补证旧预测前绑定。未训练、未新模型推理或仿真。</p>"
        '<p><a href="../A_visual_acceptance_20261211_composite_v1/summary.json">汇总</a> · '
        '<a href="verification.json">核验</a> · '
        '<a href="rejection_probes.json">24个拒收反例</a></p>'
        '<img src="composite_counterexamples.jpg" style="max-width:100%" '
        'alt="六个复合评分反例"></html>',
        encoding="utf-8",
    )
    print(json.dumps(verification), flush=True)


if __name__ == "__main__":
    main()
