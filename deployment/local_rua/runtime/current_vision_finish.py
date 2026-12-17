import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).absolute().parents[3]
OUT = ROOT / "runs/A_current_vision_sim_20261209_v1"
RUNTIME = Path(__file__).parent


def main():
    deadline = time.monotonic() + 800
    while not (OUT / "mugs_observe/result.json").exists():
        if time.monotonic() > deadline:
            raise TimeoutError("Last policy episode did not finish")
        time.sleep(2)
    for folder in ["bottle_assisted_v2", "bottle_vla_only", "mugs_staged", "mugs_observe"]:
        print("REPLAY", folder, flush=True)
        with (OUT / (folder + "_replay.log")).open("wb") as log:
            subprocess.run(
                [
                    sys.executable,
                    str(RUNTIME / "current_vision_replay.py"),
                    "--episode",
                    str(OUT / folder),
                ],
                stdout=log,
                stderr=subprocess.STDOUT,
                cwd=ROOT,
                check=True,
                timeout=180,
            )
    subprocess.run(
        [sys.executable, str(RUNTIME / "current_vision_report.py")], check=True, cwd=ROOT
    )
    (OUT / "replays_complete.json").write_text(json.dumps({"complete": True}), encoding="utf-8")


if __name__ == "__main__":
    main()
