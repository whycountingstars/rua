"""Load a real RPent/LIBERO-PRO scene, save its task card, then clean up."""

import argparse
import json
from datetime import datetime

from local_env import ROOT, configure


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", default="libero_object_swap")
    parser.add_argument("--task", type=int, default=0)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    configure()
    from pyrualean.hosts.rpent_libero import Cell, card_only

    out = ROOT / "runs" / ("card_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
    out.mkdir(parents=True)
    try:
        card = card_only(Cell(args.suite, args.task, args.seed, max_episode_steps=200), out)
        print(card.to_json())
        report = {"stage": "real_libero_pro_scene", "status": "passed", "out": str(out)}
    except Exception as exc:
        report = {
            "stage": "real_libero_pro_scene",
            "status": "failed",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "out": str(out),
        }
        raise
    finally:
        (out / "deployment_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print("OUTPUT:", out, flush=True)


if __name__ == "__main__":
    main()
