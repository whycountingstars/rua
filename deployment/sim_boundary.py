"""Verify RLinf's real step budget after LIBERO's 15 settling steps."""

import json
from datetime import datetime

from local_env import ROOT, configure


def main():
    configure()
    import numpy as np
    from robots.libero.env_server import make_env

    out = ROOT / "runs" / ("boundary_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
    out.mkdir(parents=True)
    limit = 30
    env = make_env(0, 0, "libero_object_swap", limit)
    try:
        env.reset()
        action = np.array([[0.0, 0.0, 0.0, 0.0, 0.0, 0.0, -1.0]], dtype=np.float32)
        for step in range(1, limit + 1):
            obs, reward, terminated, truncated, info = env.step(action)
            assert bool(truncated[0]) == (step == limit)
        assert not bool(terminated[0])
        report = {
            "kind": "real_simulator_step_boundary",
            "status": "passed",
            "max_episode_steps": limit,
            "steps_executed": step,
            "truncated": bool(truncated[0]),
            "environment_success": bool(terminated[0]),
        }
        (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report), flush=True)
        print("OUTPUT:", out, flush=True)
    finally:
        env.close()


if __name__ == "__main__":
    main()
