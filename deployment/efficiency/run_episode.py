import argparse
import hashlib
import json
import os
import sys
import time
from functools import partial
from pathlib import Path

from accounting import summarize_attempts
from context import bounded_history
from prompt import compact_prompt
from transport import MeteredTransport

ROOT = Path(__file__).absolute().parents[2]


def configure(out):
    sys.path.insert(0, str(ROOT / "deployment"))
    from local_env import configure as base_configure

    base_configure()
    import yaml

    isolated = out / "libero_config"
    isolated.mkdir()
    source = ROOT / "deployment/libero_config/config.yaml"
    values = yaml.safe_load(source.read_text(encoding="utf-8"))
    (isolated / "config.yaml").write_text(yaml.safe_dump(values), encoding="utf-8")
    os.environ["LIBERO_CONFIG_PATH"] = str(isolated)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("baseline", "candidate"), required=True)
    parser.add_argument("--suite", default="libero_object_swap")
    parser.add_argument("--task", type=int, default=0)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--max-episode-steps", type=int, default=600)
    parser.add_argument("--max-turns", type=int, default=6)
    parser.add_argument("--budget-s", type=float, default=300)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--bounded-context", action="store_true")
    parser.add_argument("--recent-turns", type=int, default=2)
    parser.add_argument("--known-token-budget", type=int, default=24000)
    args = parser.parse_args()
    out = args.out.absolute()
    out.mkdir(parents=True, exist_ok=False)
    source_dir = out / "source"
    source_dir.mkdir()
    for source in Path(__file__).absolute().parent.glob("*.py"):
        (source_dir / source.name).write_bytes(source.read_bytes())
    (source_dir / "manifest.json").write_text(
        json.dumps(
            {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in source_dir.glob("*.py")},
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    configure(out)
    from pyrualean._backend import Ledger
    from pyrualean.arms import ArmResult, ArmToolkit
    from pyrualean.hosts.common import RpentBackend, stop_all
    from pyrualean.hosts.rpent_libero import Cell, boot, dump_card
    from pyrualean.libero import LiberoRobot
    from pyrualean.openai_runtime import httpx_transport, run_openai_agent
    from pyrualean.play import play_episode

    cfg = json.loads((ROOT / "deployment/config.json").read_text(encoding="utf-8"))["planner"]
    if not os.environ.get(cfg["api_key_env"]):
        raise RuntimeError("Configured planner credential missing")
    cell = Cell(args.suite, args.task, args.seed, max_episode_steps=args.max_episode_steps)
    report = dict(
        schema="rua.efficiency.episode.v1",
        mode=args.mode,
        suite=args.suite,
        task=args.task,
        seed=args.seed,
        max_episode_steps=args.max_episode_steps,
        max_turns=args.max_turns,
        model=cfg["model"],
        environment_success=None,
        status="starting",
        worker_calls=0,
        vla_enabled=False,
        sam3_enabled=False,
        truth_used_for_control=False,
        deployment_ready=False,
        bounded_context=args.bounded_context,
        recent_turns=args.recent_turns,
        known_token_budget=args.known_token_budget,
    )
    ledger = Ledger()
    toolkit, daemons, meter = None, [], None
    initial_cwd = Path.cwd()
    started = time.perf_counter()
    try:
        if args.mode == "baseline":
            cli = next(
                (ROOT / "deployment/codex-cli/node_modules/@openai/codex-win32-x64").rglob(
                    "codex.exe"
                )
            )
            result = play_episode(
                cell,
                out / "episode",
                arm="cells",
                model=cfg["model"],
                reasoning_effort=cfg["reasoning_effort"],
                budget_s=args.budget_s,
                max_turns=args.max_turns,
                codex_bin=str(cli),
                base_url=cfg["base_url"],
                api_key_env=cfg["api_key_env"],
                codex_home=str(ROOT / "deployment/codex"),
                rpent_root=str(ROOT / "external/RPent"),
                max_attempts=1,
                boot_options=dict(env_only=True, sam3_enabled=False),
                primitives="no-vla",
                images="on-demand",
                feedback="rich",
            )
            aggregate = dict(
                attempt_id="codex-aggregate",
                model=cfg["model"],
                role="planner",
                usage=result.get("generation"),
                aggregation_scope="All Codex reported usage, internal retries may be opaque",
            )
            (out / "token_ledger.jsonl").write_text(json.dumps(aggregate) + "\n", encoding="utf-8")
            report.update(
                status=result["status"],
                environment_success=result.get("environment_success"),
                generation=result.get("generation"),
                accounting=summarize_attempts([aggregate]),
                env_steps=result.get("env_steps_total"),
                internal_retry_audit_complete=False,
                initial_images={
                    k: hashlib.sha256(Path(p).read_bytes()).hexdigest()
                    for k, p in json.loads((out / "episode/card.json").read_text(encoding="utf-8"))[
                        "images"
                    ].items()
                },
            )
        else:
            toolkit, daemons = boot(cell, out, env_only=True, sam3_enabled=False)
            card = dump_card(toolkit, cell, out)

            class RuntimeRobot(LiberoRobot):
                def _reported_success(self):
                    return self.done

            class CompactArm(ArmToolkit):
                def _feedback(self, before, extra):
                    full = super()._feedback(before, extra)
                    result = dict(full.result)
                    result["primitive_calls"] = [
                        {k: v for k, v in row.items() if k != "kwargs"}
                        for row in result.get("primitive_calls", [])
                    ]
                    return ArmResult(result, full.images, compact=True)

            robo = RuntimeRobot(RpentBackend(toolkit), ledger=ledger, primitives="no-vla")
            workspace = out / "workspace"
            workspace.mkdir()
            arm_class = CompactArm if args.bounded_context else ArmToolkit
            arm = arm_class(
                robo,
                arm="cells",
                workspace=workspace,
                images="on-demand",
                feedback="rich",
                max_turns=args.max_turns,
                program_timeout_s=args.budget_s,
            )
            prompt = compact_prompt(card)
            (out / "prompt.txt").write_text(prompt, encoding="utf-8")
            meter = MeteredTransport(
                httpx_transport(os.environ[cfg["api_key_env"]]),
                out / "token_ledger.jsonl",
                cfg["model"],
                known_token_budget=args.known_token_budget,
                transform=partial(bounded_history, recent_turns=args.recent_turns)
                if args.bounded_context
                else None,
            )
            report["initial_images"] = {
                k: hashlib.sha256(Path(p).read_bytes()).hexdigest() for k, p in card.images.items()
            }
            os.chdir(workspace)
            generation = run_openai_agent(
                prompt,
                list(card.images.values()),
                arm,
                model=cfg["model"],
                base_url=cfg["base_url"],
                api_key=None,
                max_turns=args.max_turns,
                budget_s=args.budget_s,
                out_dir=out,
                max_tokens=4096,
                retries=0,
                nudges=0,
                request_timeout_s=100,
                transport=meter,
                extra_body=dict(reasoning_effort=cfg["reasoning_effort"]),
                on_timeout=lambda: robo._stop_episode("timeout"),
                should_stop=lambda: robo.done,
            )
            report.update(
                status=generation["status"],
                generation=generation,
                finish=arm.finish,
                environment_success=bool(toolkit.solved()),
                env_steps=ledger.env_steps(),
                tool_turns=arm.turns,
                accounting=meter.summary(),
                internal_retry_audit_complete=True,
            )
    except BaseException as exc:
        report.update(status="failed", error_type=type(exc).__name__, error=str(exc)[:800])
        if meter is not None:
            report["accounting"] = meter.summary()
    finally:
        os.chdir(initial_cwd)
        if args.mode == "candidate":
            ledger.write_jsonl(out / "calls.jsonl")
        stop_all(toolkit, daemons)
        report["wall_s"] = time.perf_counter() - started
        report.setdefault("accounting", summarize_attempts([]))
        (out / "result.json").write_text(
            json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8"
        )
        print(
            json.dumps(
                {
                    k: report[k]
                    for k in ("mode", "status", "environment_success", "accounting", "wall_s")
                }
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
