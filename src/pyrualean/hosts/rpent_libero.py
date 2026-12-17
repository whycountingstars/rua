# Copyright 2026 PyRUA-Lean Contributors.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0

"""RPent-backed LIBERO host.

Boots RPent's own LIBERO stack (env server, Pi0.5 server, SAM3 server), builds
the same ``LiberoToolkit`` its planners use, wraps it as a :class:`Backend`
and runs one policy file against it.  Because every primitive still goes
through ``Toolkit.execute_tool``, the run produces RPent's native artifacts
(``states.json``, ``episode.mp4``, per-step images) and is judged by the same
``toolkit.solved()`` predicate as an RPent agent run.

This module needs RPent and its ``libero-pro`` extra importable; run it with
RPent's interpreter after sourcing its environment (see docs/guide.md).  One
episode per process: ``python -m pyrualean.hosts.rpent_libero run ...``.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json as json
import shutil
import signal
import sys
import time as time
from argparse import Namespace
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .._backend import Ledger as Ledger
from ..libero import LiberoRobot as LiberoRobot
from ..prompt import TaskCard
from ..prompt import render_prompt as render_prompt
from ..runner import PolicyLoadError as PolicyLoadError
from ..runner import load_policy as load_policy
from ..runner import policy_sha256 as policy_sha256
from ..runner import run_policy as run_policy
from ..sandbox import DESCRIPTION as SANDBOX_DESCRIPTION  # noqa: F401
from ..sandbox import audit_source as audit_source
from ..sandbox import make_builtins as make_builtins
from . import _episode
from .common import RESULT_SCHEMA as RESULT_SCHEMA
from .common import RpentBackend as RpentBackend
from .common import resolve_rpent_root

CARD_IMAGES = ("agentview_high.png", "wrist_high.png")


@dataclass(frozen=True)
class Cell:
    """One LIBERO evaluation cell."""

    suite: str
    task: int
    seed: int
    max_episode_steps: int = 10000
    libero_type: str = "pro"
    cuda_device: int | None = None

    @property
    def tag(self) -> str:
        return f"{self.suite.replace('libero_', '')}_t{self.task}_s{self.seed}"


def add_cell_args(parser: argparse.ArgumentParser) -> None:
    """LIBERO cell identifiers (``pyrualean play --robot libero`` and the host CLI)."""

    parser.add_argument("--suite", required=True, help="e.g. libero_object_swap")
    parser.add_argument("--task", type=int, required=True, help="task index within the suite")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--libero-type", default="pro")


def add_boot_args(parser: argparse.ArgumentParser) -> None:
    """Options of :func:`boot` that are LIBERO-specific."""

    parser.add_argument("--vla-endpoint", default=None, help="host:port of a shared Pi0.5 server")
    parser.add_argument("--sam3-endpoint", default=None, help="host:port of a shared SAM3 server")
    parser.add_argument(
        "--no-sam3", action="store_true", help="disable unavailable SAM3 segmentation"
    )


def cell_from_args(args: argparse.Namespace) -> Cell:
    return Cell(
        suite=str(args.suite),
        task=int(args.task),
        seed=int(args.seed),
        max_episode_steps=int(getattr(args, "max_episode_steps", 10000)),
        libero_type=str(getattr(args, "libero_type", "pro")),
        cuda_device=getattr(args, "cuda_device", None),
    )


def boot_options(args: argparse.Namespace) -> dict[str, Any]:
    return {
        "vla_endpoint": getattr(args, "vla_endpoint", None),
        "sam3_endpoint": getattr(args, "sam3_endpoint", None),
        "sam3_enabled": not getattr(args, "no_sam3", False),
    }


def boot(
    cell: Cell,
    out_dir: Path,
    *,
    rpent_root: str | None = None,
    env_only: bool = False,
    vla_endpoint: str | None = None,
    sam3_endpoint: str | None = None,
    sam3_enabled: bool = True,
) -> tuple[Any, list[Any]]:
    """Start RPent's servers and return ``(toolkit, daemons)``.

    ``env_only`` boots just the simulator (enough to dump a task card); the
    VLA and SAM3 clients are then ``None`` and their primitives unusable.
    ``vla_endpoint`` / ``sam3_endpoint`` (``host:port``) attach to shared,
    already running Pi0.5 / SAM3 servers instead of spawning private ones
    (RPent's own ``--vla-endpoint`` / ``--sam3-endpoint``); the simulator is
    always private to the episode.
    """

    resolve_rpent_root(rpent_root)
    from robots.libero.robot_spec import get_robot_spec, get_toolkit
    from rpent.dashboard.events import NullDashboardEventSink
    from rpent.robots.robot_spec import RunConfig
    from rpent.utils.logging import init_output_dir

    out_dir.mkdir(parents=True, exist_ok=True)
    init_output_dir(out_dir, verbose=False)
    events = NullDashboardEventSink()
    args = Namespace(
        suite=cell.suite,
        task=cell.task,
        seed=cell.seed,
        max_episode_steps=cell.max_episode_steps,
        libero_type=cell.libero_type,
        cuda_device=cell.cuda_device,
        env_endpoint=None,
        vla_endpoint=vla_endpoint,
        sam3_endpoint=sam3_endpoint,
        molmo_endpoint=None,
        planner="api",
        collect_flywheel_data=False,
        flywheel_root=None,
    )
    spec = get_robot_spec()
    components = {"env"} if env_only else (None if sam3_enabled else {"env", "vla"})
    daemons, runtime_kwargs = spec.init_runtime(args, out_dir, events, components)
    if env_only:
        runtime_kwargs.setdefault("model", None)
    if env_only or not sam3_enabled:
        runtime_kwargs.setdefault("sam3_client", None)
    memory_dir = out_dir / "_memory"
    memory_dir.mkdir(exist_ok=True)
    config = RunConfig(
        recipe_tag=cell.tag,
        output_dir=out_dir,
        prompt_vars={
            "suite": cell.suite,
            "task": cell.task,
            "seed": cell.seed,
            "recipe_tag": cell.tag,
            "memory_dir": str(memory_dir),
        },
        task_desc={"suite": cell.suite, "task": cell.task, "seed": cell.seed},
    )
    try:
        toolkit = get_toolkit(
            runtime_kwargs=runtime_kwargs,
            dashboard_events=events,
            config=config,
            mode="evaluation",
            attempts_per_session=0,
            state_output_dir=out_dir,
        )
    except BaseException:
        for daemon in reversed(daemons):
            with contextlib.suppress(Exception):
                daemon.stop()
        raise
    return toolkit, daemons


def dump_card(toolkit: Any, cell: Cell, out_dir: Path) -> TaskCard:
    """Write ``card.json`` plus the step-0 images and return the card."""

    view = toolkit.execute_tool("view_env_state", {"step": 0}).result
    raw = view.get("state") or {}
    qpos = [float(v) for v in raw.get("robot0_gripper_qpos", (0.0, 0.0))]
    card_dir = out_dir / "card"
    card_dir.mkdir(exist_ok=True)
    images: dict[str, str] = {}
    for name in CARD_IMAGES:
        try:
            source = toolkit.state.artifact_path(name, step=0)
        except Exception:  # noqa: BLE001 - optional artifact
            continue
        if source.is_file():
            target = card_dir / name
            shutil.copyfile(source, target)
            images[name.split("_")[0]] = str(target)
    card = TaskCard(
        suite=cell.suite,
        task=cell.task,
        seed=cell.seed,
        task_language=str(view.get("task_language") or ""),
        object_names=[str(n) for n in raw.get("object_names", [])],
        eef_pos=[float(v) for v in raw.get("robot0_eef_pos", (0.0, 0.0, 0.0))],
        eef_quat=[float(v) for v in raw.get("robot0_eef_quat", (0.0, 0.0, 0.0, 1.0))],
        gripper_opening=abs(qpos[0]) + abs(qpos[1]) if len(qpos) >= 2 else 0.0,
        images=images,
        max_env_steps=cell.max_episode_steps,
    )
    (out_dir / "card.json").write_text(card.to_json() + "\n", encoding="utf-8")
    return card


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def run_episode(
    policy_path: Path,
    cell: Cell,
    out_dir: Path,
    *,
    timeout_s: float = 1200.0,
    rpent_root: str | None = None,
) -> dict[str, Any]:
    """Run one policy file for one cell and write ``result.json``."""

    return _episode.run_episode(
        sys.modules[__name__], "libero", policy_path, cell, out_dir,
        timeout_s=timeout_s, rpent_root=rpent_root,
    )


def _install_sigterm() -> None:
    def handler(signum: int, frame: Any) -> None:  # noqa: ARG001
        raise KeyboardInterrupt(f"signal {signum}")

    with contextlib.suppress(ValueError):  # not in the main thread
        signal.signal(signal.SIGTERM, handler)


def card_only(cell: Cell, out_dir: Path, *, rpent_root: str | None = None) -> TaskCard:
    """Boot only the simulator, dump the task card and shut down."""

    toolkit, daemons = boot(cell, out_dir, rpent_root=rpent_root, env_only=True)
    try:
        return dump_card(toolkit, cell, out_dir)
    finally:
        with contextlib.suppress(Exception):
            toolkit.close()
        for daemon in reversed(daemons):
            with contextlib.suppress(Exception):
                daemon.stop()


def _add_cell_args(parser: argparse.ArgumentParser) -> None:
    add_cell_args(parser)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cuda-device", type=int, default=None)
    parser.add_argument("--max-episode-steps", type=int, default=10000)
    parser.add_argument("--rpent-root", default=None)


def _cell(args: argparse.Namespace) -> Cell:
    return cell_from_args(args)


def main(argv: list[str] | None = None) -> int:
    return _episode.main(sys.modules[__name__], "libero", argv)


if __name__ == "__main__":
    raise SystemExit(main())
