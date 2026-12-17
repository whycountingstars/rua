import argparse
import ast
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

from deployment.local_rua.evaluation.model_wait_ledger import load_calls, summarize_calls

ROOT = Path(__file__).absolute().parents[3]


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def declared_map():
    source = ROOT / "external/LIBERO-PRO/liberopro/liberopro/benchmark/libero_suite_task_map.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    mapping = next(
        ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "libero_task_map" for t in node.targets)
    )
    for base in ("libero_spatial", "libero_object", "libero_goal", "libero_10"):
        for variant in ("swap", "task", "lan", "object"):
            mapping[f"{base}_{variant}"] = mapping[base]
    return mapping, source


def catalog_audit():
    evaluation = ROOT / "deployment/local_rua/evaluation"
    catalog_path = evaluation / "benchmark_catalog_20261209.json"
    catalog = load(catalog_path)
    mapping, source = declared_map()
    base = source.parent.parent
    tasks = []
    for suite in catalog["suites"][0]["suite_ids"]:
        for index, name in enumerate(mapping[suite]):
            bddl = base / "bddl_files" / suite / f"{name}.bddl"
            initial = base / "init_files" / suite / f"{name}.pruned_init"
            tasks.append(
                {
                    "suite_id": suite,
                    "task_id": index,
                    "name": name,
                    "bddl": str(bddl.relative_to(ROOT)),
                    "bddl_exists": bddl.is_file(),
                    "bddl_sha256": sha(bddl) if bddl.is_file() else None,
                    "init_states": str(initial.relative_to(ROOT)),
                    "init_states_exists": initial.is_file(),
                    "init_states_sha256": sha(initial) if initial.is_file() else None,
                }
            )
    manifest_path = ROOT / catalog["suites"][0]["exposure_source"]
    manifest = [json.loads(line) for line in manifest_path.read_text().splitlines()]
    for row in tasks:
        group = row["suite_id"] + "/bddl:" + str(row["bddl_sha256"])
        matching = [item for item in manifest if item["split_group"] == group]
        row["checked_r2_exposure_rows"] = dict(
            Counter(item["source"] + ":" + item["split"] for item in matching)
        )
    source_catalog = ROOT / "deployment/benchmarks/catalog.py"
    tree = ast.parse(source_catalog.read_text(encoding="utf-8"))
    prior = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        name = next((t.id for t in node.targets if isinstance(t, ast.Name)), None)
        if name in ("TASKS", "PACKAGE9_TASKS"):
            for family, task, *_ in ast.literal_eval(node.value):
                prior.setdefault((f"libero_{family}_swap", task), []).append(name)
    candidates = catalog["suites"][0]["held_out_candidates"]
    exposures = [
        {
            **item,
            "historical_screen_catalogs": prior.get((item["suite_id"], item["task_id"]), []),
            "scope": (
                "Candidate, not certified held-out; "
                "absence of model-training overlap alone is insufficient"
            ),
        }
        for item in candidates
    ]
    return {
        "catalog_sha256": sha(catalog_path),
        "protocol_sha256": sha(evaluation / "benchmark_protocol_20261209.json"),
        "map_source_sha256": sha(source),
        "manifest_sha256": sha(manifest_path),
        "historical_screen_source_sha256": sha(source_catalog),
        "task_index_scope": "Declared map with task_order_index=0; base ten-task order is identity",
        "tasks": tasks,
        "counts": {
            "tasks": len(tasks),
            "bddl_exists": sum(item["bddl_exists"] for item in tasks),
            "init_states_exist": sum(item["init_states_exists"] for item in tasks),
        },
        "candidate_exposure": exposures,
        "scope": "File inventory, not runtime acceptance or unseen-layout certification",
    }


def planner_audit(run):
    calls = load_calls(run / "model_wait.jsonl")
    receipts = []
    for call in calls:
        request = run / "requests" / f"{call['request_id']}_request.json"
        response = run / "requests" / f"{call['request_id']}_response.json"
        raw = load(response)
        usage = raw["usage"]
        normalized = call["usage"]
        assert normalized["input_tokens"] == usage["prompt_tokens"]
        assert normalized["output_tokens"] == usage["completion_tokens"]
        assert normalized["total_tokens"] == usage["total_tokens"]
        assert normalized["cached_input_tokens"] == usage["prompt_tokens_details"]["cached_tokens"]
        content = raw["choices"][0]["message"]["content"].strip()
        if content.startswith("```"):
            content = content.split("\n", 1)[1].rsplit("```", 1)[0].strip()
        assert json.loads(content) == load(run / "plan.json")
        receipts.append(
            {
                "request_id": call["request_id"],
                "request_sha256": sha(request),
                "response_sha256": sha(response),
                "response_model": raw["model"],
                "usage_matches": True,
                "plan_matches": True,
            }
        )
    request_ids = {
        p.name.removesuffix("_request.json") for p in (run / "requests").glob("*_request.json")
    }
    assert request_ids == {call["request_id"] for call in calls}
    return {
        "run": str(run.relative_to(ROOT)),
        "summary": summarize_calls(calls),
        "raw_receipts": receipts,
        "limits": (
            "Plan-only model smoke, not full episode success; no independent wall timestamp source"
        ),
    }


def vision_audit(run):
    calls = load_calls(run / "model_wait.jsonl")
    observations_path = run / "vision/observations.jsonl"
    observations = [json.loads(line) for line in observations_path.read_text().splitlines()]
    assert {row["frame_id"] for row in observations} == {row["request_id"] for row in calls}
    pixels = []
    for observation in observations:
        path = observations_path.parent / observation["rgb_file"]
        with Image.open(path) as image:
            rgb = np.asarray(image.convert("RGB"))
        pixel_sha = hashlib.sha256(rgb.tobytes()).hexdigest()
        assert pixel_sha == observation["original_pixel_sha256"]
        call = next(row for row in calls if row["request_id"] == observation["frame_id"])
        assert call["usage_applicable"] is False
        assert call["server_inference_s"] == observation["model_pipeline_s"]
        pixels.append(
            {
                "frame_id": observation["frame_id"],
                "original_pixel_sha256": pixel_sha,
                "processed_pixel_sha256": observation["pixel_sha256"],
                "model_source": observation["source"],
                "model_checkpoint_sha256": observation["checkpoint_sha256"],
            }
        )
    return {
        "run": str(run.relative_to(ROOT)),
        "summary": summarize_calls(calls),
        "pixels": pixels,
        "limits": "Input identity and accounting audit, not detection accuracy or task completion",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = {
        "date": "2026-12-09",
        "catalog": catalog_audit(),
        "planner": planner_audit(ROOT / "runs/A_online_plan_20261209_v1"),
        "vision": vision_audit(ROOT / "runs/A_learned_perception_20261209_v1"),
        "B_new_model_or_simulator_calls": 0,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, ensure_ascii=False)
    print(json.dumps({"out": str(args.out), "catalog": result["catalog"]["counts"]}))


if __name__ == "__main__":
    main()
