import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).absolute().parents[3]
OUT = ROOT / "runs/A_task_fit_20261209_v1"


def main():
    deadline = time.monotonic() + 400
    while not (OUT / "control/part/result.json").exists():
        if time.monotonic() > deadline:
            raise TimeoutError("Part control episode not finished")
        time.sleep(2)
    for route in ["direct", "center", "part"]:
        print("REPLAY", route, flush=True)
        with (OUT / ("replay_" + route + ".log")).open("wb") as log:
            subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "deployment/local_rua/runtime/current_vision_replay.py"),
                    "--episode",
                    str(OUT / "control" / route),
                ],
                cwd=ROOT,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=120,
                check=True,
            )
    subprocess.run(
        [sys.executable, str(Path(__file__).with_name("task_fit_review.py"))], check=True, cwd=ROOT
    )
    (OUT / "replays_complete.json").write_text(json.dumps({"complete": True}), encoding="utf-8")


if __name__ == "__main__":
    main()
