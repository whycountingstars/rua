#!/usr/bin/env python3
"""Compare two 4B delegation budgets on a small, paired LIBERO-PRO pilot."""

from __future__ import annotations

import argparse
import json
import os
import socket
import statistics
from collections import Counter
from pathlib import Path

from run_flash_liberopro import (
    KEY_ENV,
    REPO,
    RPENT_REVISION,
    revision,
    run_case,
    score,
    write_codex_catalog,
    write_json,
)

CASES = (
    ("libero_object_swap", 0, 0),
    ("libero_spatial_swap", 2, 0),
    ("libero_10_swap", 0, 0),
)
BUDGETS = ((4, 120), (8, 240))


def write_summary(path: Path, rows: list[dict]) -> None:
    by_budget = {}
    for max_cells, budget_s in BUDGETS:
        group = [row for row in rows if row["coder_budget"] == [max_cells, budget_s]]
        valid = [row for row in group if score(row) != "infrastructure_error"]
        solved = [row for row in valid if row["environment_success"]]
        by_budget[f"{max_cells} cells / {budget_s} s"] = {
            "finished": len(group),
            "expected": len(CASES),
            "verdicts": Counter(map(score, group)),
            "delegation_statuses": Counter(
                call["status"] for row in valid for call in row["delegations"]
            ),
            "delegations": sum(len(row["delegations"]) for row in valid),
            "coder_python_cells": sum(
                call.get("python_cells", 0) for row in valid for call in row["delegations"]
            ),
            "median_successful_episode_s": (
                statistics.median(row["elapsed_s"] for row in solved) if solved else None
            ),
        }
    write_json(path, {"by_budget": by_budget, "episodes": rows})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=Path, help="existing R artifacts directory")
    parser.add_argument("--logs", required=True, type=Path, help="existing R logs directory")
    parser.add_argument("--coder-base-url", required=True)
    parser.add_argument("--gpu", required=True, type=int)
    parser.add_argument("--rpent-root", required=True)
    parser.add_argument("--codex-bin", required=True)
    parser.add_argument("--vla-endpoint", required=True)
    parser.add_argument("--sam3-endpoint", required=True)
    args = parser.parse_args()
    if not os.environ.get(KEY_ENV):
        parser.error(f"set {KEY_ENV} before launching")
    if revision(args.rpent_root) != RPENT_REVISION:
        parser.error("use the RPent revision pinned by the paper (886b3b2)")
    if (args.run / "pilot_summary.json").exists():
        parser.error("the pilot output already exists")
    os.umask(0o077)
    args.run = args.run.resolve()
    args.logs = args.logs.resolve()
    catalog = args.run / "codex-flash-catalog.json"
    write_codex_catalog(catalog)
    manifest = args.run / "manifest.md"
    with manifest.open("a") as out:
        print(f"- Pilot code: {REPO} at {revision(REPO)}.", file=out)
        print(f"- RPent code: {args.rpent_root} at {RPENT_REVISION}.", file=out)
        print(f"- Pilot host: {socket.gethostname()}, simulator GPU {args.gpu}.", file=out)
        print(f"- Robot services: Pi0.5 at {args.vla_endpoint}, SAM3 at {args.sam3_endpoint}.", file=out)
        print(
            "- Flash: high reasoning, Codex 0.155.1, 1,000,000 context, "
            "945,000 compaction, 40 top-level decisions, 7,200 s policy budget.",
            file=out,
        )
        print(f"- Cases (suite, task, seed): {CASES}.", file=out)
        print(f"- Delegation budgets (cells, seconds): {BUDGETS}.", file=out)
        print(f"- Results: {args.run / 'pilot_summary.json'}.", file=out)

    rows = []
    for index, case in enumerate(CASES):
        budgets = BUDGETS if index % 2 == 0 else reversed(BUDGETS)
        for max_cells, budget_s in budgets:
            row = run_case(
                case, args.gpu, args, args.logs, catalog,
                coder_budget=(max_cells, budget_s),
            )
            rows.append(row)
            write_summary(args.run / "pilot_summary.json", rows)
            print(json.dumps(row), flush=True)
    with manifest.open("a") as out:
        print(f"- Status: pilot completed ({len(rows)} episode results).", file=out)


if __name__ == "__main__":
    main()
