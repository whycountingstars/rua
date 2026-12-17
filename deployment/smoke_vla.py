"""Execute two real remote VLA chunks in the local RPent/PRO environment."""

import json
from datetime import datetime

from local_env import ROOT, configure


def main():
    configure()
    from pyrualean._backend import Ledger
    from pyrualean.hosts.common import RpentBackend, stop_all
    from pyrualean.hosts.rpent_libero import Cell, boot, dump_card
    from pyrualean.libero import LiberoRobot

    config = json.loads((ROOT / "deployment/config.json").read_text(encoding="utf-8"))
    cell = Cell(config["suite"], config["task"], config["seed"], max_episode_steps=200)
    out = ROOT / "runs" / ("vla_smoke_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
    out.mkdir(parents=True)
    ledger = Ledger()
    toolkit, daemons = None, []
    report = {
        "kind": "real_remote_vla_local_pro",
        "status": "starting",
        "environment_success": False,
        "scope": "two VLA chunks; pipeline validation, not a task evaluation",
    }
    try:
        toolkit, daemons = boot(
            cell, out, vla_endpoint=config["vla"]["endpoint"], sam3_enabled=False
        )
        card = dump_card(toolkit, cell, out)
        robo = LiberoRobot(RpentBackend(toolkit), ledger=ledger)
        before = robo.state()
        contact = robo.pi0_doubled(card.task_language, max_chunks=2)
        after = robo.state()
        report.update(
            status="passed",
            env_steps=ledger.env_steps(),
            model_chunks=contact.chunks_used,
            environment_success=bool(toolkit.solved()),
            before_eef=list(before.eef_pos),
            after_eef=list(after.eef_pos),
        )
        assert contact.chunks_used >= 1 and ledger.env_steps() >= 1
    except Exception as exc:
        report.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        ledger.write_jsonl(out / "calls.jsonl")
        stop_all(toolkit, daemons)
        (out / "result.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
        print("OUTPUT:", out, flush=True)


if __name__ == "__main__":
    main()
