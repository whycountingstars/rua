#!/usr/bin/env python3
"""Run the 40 LIBERO-PRO swap tasks with Flash on the PyRUA-Lean code arm."""

import argparse
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time

REPO = Path(__file__).resolve().parents[1]
SUITES = ("libero_object_swap", "libero_spatial_swap", "libero_goal_swap", "libero_10_swap")
BASE_URL = "https://token-plan.maas.qianwenaiapi.com/compatible-mode/v1"
MODEL = "qwen3.8-flash"
KEY_ENV = "PYRUALEAN_FLASH_KEY"
RPENT_REVISION = "886b3b274d3dd30bbc15615ea512d65ae90bc8b3"
MODEL_CONTEXT_WINDOW = 1000000
COMPACT_AT = 945000
MAX_TURNS = 40
BUDGET_S = 7200
# The wrapper allows extra time for simulator startup and result writing.
PROCESS_TIMEOUT_S = BUDGET_S + 1200


def revision(repo):
    return subprocess.check_output(["git", "-C", repo, "rev-parse", "HEAD"], text=True).strip()


def write_json(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n")
    temporary.replace(path)


def write_codex_catalog(path):
    # Codex otherwise clamps an unknown model to its 272K fallback even when
    # config.toml sets a larger window. Reuse the paper's fallback-equivalent
    # entry so model instructions, tools, and feedback handling stay the same.
    source = REPO / "src/pyrualean/codex-catalog-gpt-6-astra-fallback.json"
    catalog = json.loads(source.read_text())
    model = next(entry for entry in catalog["models"] if entry["slug"] == "gpt-6-astra")
    model.update(
        slug=MODEL,
        display_name="Qwen3.8 Flash",
        context_window=MODEL_CONTEXT_WINDOW,
        max_context_window=MODEL_CONTEXT_WINDOW,
        effective_context_window_percent=100,
    )
    write_json(path, catalog)


def run_case(case, gpu, args, logs, catalog, *, coder_budget=None):
    suite, task, seed = case
    case_name = f"{suite}_t{task}_s{seed}"
    if coder_budget:
        case_name += f"_c{coder_budget[0]}_{coder_budget[1]}s"
    case_dir = logs / case_name
    case_dir.mkdir()
    config = case_dir / "libero_config"
    config.mkdir()
    codex_home = case_dir / "codex_home"
    codex_home.mkdir()
    (codex_home / "config.toml").write_text(
        'approval_policy = "never"\n'
        f"model_context_window = {MODEL_CONTEXT_WINDOW}\n"
        f"model_auto_compact_token_limit = {COMPACT_AT}\n"
        f"model_catalog_json = {json.dumps(str(catalog))}\n"
        "\n[features]\nmemories = false\nmulti_agent = false\nmulti_agent_v2 = false\n"
    )
    env = dict(
        os.environ,
        PYTHONPATH=f"{REPO / 'src'}:{args.rpent_root}",
        LIBERO_CONFIG_PATH=str(config),
        PYRUALEAN_CODEX_RETRIES="2",
    )
    env.pop("CODEX_AUTO_COMPACT_TOKEN_LIMIT", None)
    cmd = [
        sys.executable, "-m", "pyrualean", "play",
        "--arm", "cells", "--suite", suite, "--task", str(task), "--seed", str(seed),
        "--out", str(case_dir), "--cuda-device", str(gpu),
        "--rpent-root", args.rpent_root, "--python", sys.executable,
        "--codex-bin", args.codex_bin, "--codex-home", str(codex_home),
        "--model", MODEL, "--reasoning", "high",
        "--max-turns", str(MAX_TURNS), "--budget-s", str(BUDGET_S),
        "--guides", "--images", "on-demand", "--feedback", "pure",
        "--base-url", BASE_URL, "--api-key-env", KEY_ENV,
        "--vla-endpoint", args.vla_endpoint, "--sam3-endpoint", args.sam3_endpoint,
    ]
    if coder_budget:
        cmd += [
            "--coder-base-url", args.coder_base_url,
            "--coder-max-cells", str(coder_budget[0]),
            "--coder-budget-s", str(coder_budget[1]),
        ]
    if coder_budget and getattr(args, "coder_scoped", False):
        cmd.append("--coder-scoped")
    if coder_budget and getattr(args, "coder_no_thinking", False):
        cmd.append("--coder-no-thinking")
    if coder_budget and getattr(args, "coder_appearance_evidence", False):
        cmd.append("--coder-appearance-evidence")
    if coder_budget and getattr(args, "coder_route_observations", False):
        cmd.append("--coder-route-observations")
    started = time.monotonic()
    with (case_dir / "driver.log").open("wb") as log:
        try:
            code = subprocess.run(
                cmd, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=PROCESS_TIMEOUT_S
            ).returncode
        except subprocess.TimeoutExpired:
            code = 124
    result_file = case_dir / "result.json"
    result = json.loads(result_file.read_text()) if result_file.is_file() else {}
    generation = result.get("generation") or {}
    row = dict(
        suite=suite,
        task=task,
        seed=seed,
        status=result.get("status", "process_timeout" if code == 124 else "missing_result"),
        environment_success=result.get("environment_success"),
        policy_wall_s=result.get("policy_wall_s"),
        total_wall_s=result.get("total_wall_s"),
        elapsed_s=round(time.monotonic() - started, 3),
        tool_turns=result.get("tool_turns"),
        model_responses=count_model_responses(codex_home),
        env_steps=result.get("env_steps"),
        input_tokens=generation.get("input_tokens"),
        cached_input_tokens=generation.get("cached_input_tokens"),
        output_tokens=generation.get("output_tokens"),
        total_tokens=generation.get("total_tokens"),
        compactions=generation.get("compactions"),
        error=result.get("error") or result.get("reason"),
        process_exit=code,
        result=str(result_file),
    )
    if coder_budget:
        row["coder_budget"] = list(coder_budget)
        row["delegations"] = result.get("delegations", [])
        row["planner_python_cells"] = len(list((case_dir / "workspace").glob("cell_*.py")))
    return row


def count_model_responses(codex_home):
    response_ids = set()
    for rollout in (codex_home / "sessions").rglob("rollout-*.jsonl"):
        with rollout.open(encoding="utf-8") as stream:
            for line in stream:
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if event.get("type") == "token_usage_record":
                    response_id = event["payload"].get("response_id")
                    if response_id:
                        response_ids.add(response_id)
    return len(response_ids) if response_ids else None


def score(row):
    if row["environment_success"]:
        return "success"
    if row["status"] in ("completed", "call_budget", "timeout"):
        return "task_failure"
    return "infrastructure_error"


def write_summary(artifacts, cases, rows):
    rows = sorted(rows, key=lambda row: (SUITES.index(row["suite"]), row["task"]))
    by_suite = {}
    for suite in SUITES:
        counts = Counter(score(row) for row in rows if row["suite"] == suite)
        by_suite[suite] = dict(counts, expected=sum(case[0] == suite for case in cases))
    write_json(
        artifacts / "summary.json",
        dict(
            expected=len(cases),
            finished=len(rows),
            counts=Counter(map(score, rows)),
            by_suite=by_suite,
            episodes=rows,
        ),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_id")
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--gpus", type=int, nargs="+", required=True, help="One GPU index per slot.")
    parser.add_argument("--rpent-root", default=os.environ.get("RPENT_ROOT"), required="RPENT_ROOT" not in os.environ)
    parser.add_argument("--codex-bin", default=os.environ.get("PYRUALEAN_CODEX_BIN", "codex"))
    parser.add_argument("--vla-endpoint", required=True)
    parser.add_argument("--sam3-endpoint", required=True)
    parser.add_argument("--storage", type=Path, default=Path("/mnt/conda/wuchh/robot_harness"))
    args = parser.parse_args()
    if not re.fullmatch(r"R-\d{8}-[a-f0-9]{4}", args.run_id):
        parser.error("run_id must be a new R-YYYYMMDD-ab12 identifier")
    if not os.environ.get(KEY_ENV):
        parser.error(f"set {KEY_ENV} before launching")
    if revision(args.rpent_root) != RPENT_REVISION:
        parser.error("use the RPent revision pinned by the paper (886b3b2)")

    os.umask(0o077)
    artifacts = args.storage / "artifacts" / args.run_id
    logs = args.storage / "logs" / args.run_id
    if artifacts.exists() or logs.exists():
        parser.error(f"run ID already exists: {args.run_id}")
    artifacts.mkdir()
    logs.mkdir()
    cases = [(suite, task, args.seed) for task in range(10) for suite in SUITES]
    catalog = artifacts / "codex-flash-catalog.json"
    write_codex_catalog(catalog)
    manifest = artifacts / "manifest.md"
    manifest_body = (
        f"# {args.run_id}\n\n"
        f"- Planner: {MODEL}, high reasoning, Codex 0.155.1, {BASE_URL}.\n"
        f"- Host: {socket.gethostname()}, GPU slots {args.gpus}.\n"
        f"- PyRUA-Lean: {REPO}, commit {revision(REPO)}.\n"
        f"- RPent: {args.rpent_root}, commit {RPENT_REVISION}.\n"
        f"- Robot services: Pi0.5 SFT at {args.vla_endpoint}; SAM3 at {args.sam3_endpoint}.\n"
        f"- 40 LIBERO-PRO swap tasks, 10 per suite, seed {args.seed}; "
        f"{MAX_TURNS} PyRUA-Lean decision calls, {BUDGET_S} s policy budget.\n"
        f"- Context: {MODEL_CONTEXT_WINDOW} tokens, compaction at {COMPACT_AT}. "
        "Guides enabled, on-demand images, pure feedback, clean Codex home per episode.\n"
        f"- Logs and per-case results: {logs}.\n"
        f"- Aggregation: {artifacts / 'summary.json'}.\n"
    )
    manifest.write_text(manifest_body + "- Status: running.\n")
    write_json(artifacts / "cases.json", [dict(zip(("suite", "task", "seed"), case)) for case in cases])
    rows = []
    write_summary(artifacts, cases, rows)
    queue = iter(cases)
    with ThreadPoolExecutor(max_workers=len(args.gpus)) as pool:
        running = {}
        for gpu in args.gpus:
            case = next(queue, None)
            if case:
                running[pool.submit(run_case, case, gpu, args, logs, catalog)] = gpu
        while running:
            finished, _ = wait(running, return_when=FIRST_COMPLETED)
            for future in finished:
                gpu = running.pop(future)
                row = future.result()
                rows.append(row)
                print(json.dumps(row), flush=True)
                write_summary(artifacts, cases, rows)
                case = next(queue, None)
                if case:
                    running[pool.submit(run_case, case, gpu, args, logs, catalog)] = gpu
    manifest.write_text(manifest_body + f"- Status: finished, {dict(Counter(map(score, rows)))}.\n")


if __name__ == "__main__":
    main()
