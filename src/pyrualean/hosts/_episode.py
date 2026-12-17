# Copyright 2026 PyRUA-Lean Contributors.
# Licensed under the Apache License, Version 2.0 (the "License");
# https://www.apache.org/licenses/LICENSE-2.0

"""Shared host lifecycle; robot-specific boot, scoring and CLI hooks stay on the host."""

from __future__ import annotations

import argparse
import contextlib
import json
import shutil
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any


def run_episode(
    host: ModuleType,
    robot: str,
    policy_path: Path,
    cell: Any,
    out_dir: Path,
    *,
    timeout_s: float,
    rpent_root: str | None,
    boot_options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    created_at = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    options = dict(boot_options or {})
    metadata = (
        {"libero_type": cell.libero_type}
        if robot == "libero"
        else {
            "split" if robot == "robocasa" else "task_config": cell.suite,
            "boot_options": options,
        }
    )
    result: dict[str, Any] = {
        "schema": host.RESULT_SCHEMA,
        "system": "pyrualean",
        "backend": robot,
        **({"robot": robot} if robot != "libero" else {}),
        "suite": cell.suite,
        "task": cell.task,
        "seed": cell.seed,
        "task_language": None,
        "policy": {
            "path": str(policy_path),
            "sha256": host.policy_sha256(policy_path),
            "bytes": policy_path.stat().st_size,
        },
        "environment_success": False,
        "status": "boot_error",
        "reason": None,
        "error": None,
        "calls": 0,
        "stateful_calls": 0,
        "env_steps": 0,
        "env_steps_total": None,
        "policy_wall_s": None,
        "startup_s": None,
        "total_wall_s": None,
        "timeout_s": timeout_s,
        "max_episode_steps": cell.max_episode_steps,
        "prompt": None,
        "host": {"python": sys.executable, "cuda_device": cell.cuda_device, **metadata},
        "created_at": created_at,
        "notes": [],
    }
    shutil.copyfile(policy_path, out_dir / "policy.py")
    toolkit, daemons, ledger = None, [], host.Ledger()
    try:
        toolkit, daemons = host.boot(cell, out_dir, rpent_root=rpent_root, **options)
        result["host"]["rpent_root"] = str(host.resolve_rpent_root(rpent_root))
        result["startup_s"] = time.perf_counter() - started
        backend = getattr(host, "make_backend", host.RpentBackend)(toolkit)
        card = host.dump_card(toolkit, cell, out_dir)
        result["task_language"] = card.task_language
        bundle = host.render_prompt(card, budget_s=int(timeout_s))
        prompt_text = bundle.text()
        (out_dir / "prompt.txt").write_text(prompt_text, encoding="utf-8")
        result["prompt"] = {
            "chars": len(prompt_text),
            "sha256": host._sha256_text(prompt_text),
            "images": list(bundle.images),
        }
        robo = getattr(host, f"{robot.title()}Robot")(backend, ledger=ledger)
        host._install_sigterm()
        scratch = out_dir / "workspace"
        scratch.mkdir(exist_ok=True)
        result["host"]["sandbox"] = host.SANDBOX_DESCRIPTION
        result["policy"]["sandbox_flags"] = host.audit_source(
            policy_path.read_text(encoding="utf-8", errors="replace"), workspace=scratch
        )
        try:
            policy = host.load_policy(policy_path, builtins=host.make_builtins(scratch))
        except host.PolicyLoadError as exc:
            result.update(
                status="error",
                reason="load",
                error={"type": "PolicyLoadError", "message": str(exc)},
            )
        else:
            with open(out_dir / "policy_output.txt", "w", encoding="utf-8") as handle:
                with contextlib.redirect_stdout(handle), contextlib.redirect_stderr(handle):
                    outcome = host.run_policy(policy, robo, timeout_s=timeout_s)
            result.update(
                status=outcome.status, reason=outcome.reason, policy_wall_s=outcome.elapsed_s
            )
            if outcome.error_type:
                result["error"] = {
                    "type": outcome.error_type,
                    "message": outcome.error_message,
                    "traceback": outcome.traceback,
                }
        if robot == "libero":
            result["environment_success"] = bool(toolkit.solved())
        elif robot == "robocasa":
            result["environment_success"] = bool(backend.solved())
        else:
            result["environment_success"] = backend.solved()
        result["env_steps_total"] = backend.env_steps()
    except BaseException as exc:
        result["error"] = {"type": type(exc).__name__, "message": str(exc)}
        if result["status"] == "boot_error":
            result["notes"].append("host failed before the policy started")
        else:
            result["status"] = "error"
        if isinstance(exc, KeyboardInterrupt):
            result["reason"] = "interrupted"
    finally:
        result.update(
            calls=len(ledger), stateful_calls=ledger.stateful_calls(), env_steps=ledger.env_steps()
        )
        ledger.write_jsonl(out_dir / "calls.jsonl")
        if robot == "libero":
            if toolkit is not None:
                with contextlib.suppress(Exception):
                    toolkit.close()
            for daemon in reversed(daemons):
                with contextlib.suppress(Exception):
                    daemon.stop()
        else:
            host.stop_all(toolkit, daemons)
        result["total_wall_s"] = time.perf_counter() - started
        (out_dir / "result.json").write_text(
            json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    return result


def main(host: ModuleType, robot: str, argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog=f"python -m pyrualean.hosts.rpent_{robot}", description=host.__doc__
    )
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run one policy file for one cell")
    run.add_argument("--policy", type=Path, required=True)
    run.add_argument("--timeout-s", type=float, default=1200.0)
    host._add_cell_args(run)
    card = sub.add_parser("card", help="dump the task card for one cell")
    host._add_cell_args(card)
    args = parser.parse_args(argv)
    cell = host._cell(args) if robot == "libero" else host.cell_from_args(args)
    options = {} if robot == "libero" else {"boot_options": host.boot_options(args)}
    if args.command == "run":
        result = host.run_episode(
            args.policy.resolve(),
            cell,
            args.out.resolve(),
            timeout_s=args.timeout_s,
            rpent_root=args.rpent_root,
            **options,
        )
        print(
            json.dumps(
                {
                    k: result[k]
                    for k in (
                        "status",
                        "reason",
                        "environment_success",
                        "calls",
                        "env_steps",
                        "policy_wall_s",
                    )
                },
                ensure_ascii=False,
            )
        )
        return 0 if result["status"] != "boot_error" else 2
    card_obj = host.card_only(cell, args.out.resolve(), rpent_root=args.rpent_root, **options)
    print(card_obj.to_json())
    return 0
