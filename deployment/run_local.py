"""Run Codex over the real local PRO simulator, optionally with remote VLA."""

import argparse
import json
import os
from datetime import datetime

from local_env import ROOT, configure


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sim-only", action="store_true")
    parser.add_argument("--max-turns", type=int)
    parser.add_argument("--budget-s", type=float)
    parser.add_argument("--max-episode-steps", type=int)
    configure()
    from pyrualean.coder import add_coder_args, coder_config

    add_coder_args(parser)
    args = parser.parse_args()
    coder = coder_config(parser, args)
    config = json.loads((ROOT / "deployment/config.json").read_text(encoding="utf-8"))
    planner = config["planner"]
    if not os.environ.get(planner["api_key_env"]):
        raise SystemExit(f"Missing configured API key variable: {planner['api_key_env']}")
    from pyrualean.hosts.rpent_libero import Cell
    from pyrualean.play import play_episode

    cli = next(
        (ROOT / "deployment/codex-cli/node_modules/@openai/codex-win32-x64").rglob("codex.exe")
    )
    out = (
        ROOT
        / "runs"
        / (("planner_" if args.sim_only else "episode_") + datetime.now().strftime("%Y%m%d_%H%M%S"))
    )
    options = {"sam3_enabled": config["sam3_enabled"]}
    if args.sim_only:
        options["env_only"] = True
    else:
        options["vla_endpoint"] = config["vla"]["endpoint"]
    result = play_episode(
        Cell(
            config["suite"],
            config["task"],
            config["seed"],
            max_episode_steps=args.max_episode_steps or config["max_episode_steps"],
        ),
        out,
        arm="cells",
        model=planner["model"],
        reasoning_effort=planner["reasoning_effort"],
        budget_s=args.budget_s or config["budget_s"],
        max_turns=args.max_turns or config["max_turns"],
        codex_bin=str(cli),
        base_url=planner["base_url"],
        api_key_env=planner["api_key_env"],
        codex_home=str(ROOT / "deployment/codex"),
        rpent_root=str(ROOT / "external/RPent"),
        boot_options=options,
        max_attempts=1,
        primitives="no-vla" if args.sim_only else "full",
        coder=coder,
    )
    print(
        json.dumps(
            {
                k: result.get(k)
                for k in ("status", "error", "environment_success", "calls", "env_steps", "finish")
            },
            indent=2,
        )
    )
    print("OUTPUT:", out, flush=True)
    return 0 if result["status"] not in ("boot_error", "error", "timeout") else 2


if __name__ == "__main__":
    raise SystemExit(main())
