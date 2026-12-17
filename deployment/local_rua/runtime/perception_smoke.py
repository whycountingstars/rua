import json
import os
import sys
from pathlib import Path

os.environ.setdefault("RUA_LOCAL_ROOT", "D:/RUA_Local")
ROOT = Path(os.environ["RUA_LOCAL_ROOT"])
sys.path.insert(0, str(ROOT / "deployment/hybrid"))
sys.path.insert(0, str(ROOT / "deployment/local_rua/evaluation"))

import robosuite.models
from model_wait_ledger import ModelWaitLedger
from simulation import LocalSimulation
from visual_acceptance import LearnedVision

out = ROOT / "runs/A_learned_perception_20261209_v1"
out.mkdir(exist_ok=False)
robosuite.models.assets_root = str(ROOT / ".venv/Lib/site-packages/robosuite/models/assets")
sim = LocalSimulation("libero_10", 7, 0, 1200, out)
try:
    ledger = ModelWaitLedger(out / "model_wait.jsonl", episode_id=out.name)
    vision = LearnedVision(out / "vision", ledger)
    captured, predicted = vision.observe(sim)
    result = {name: vision.locate(captured, predicted, name, cavity=name == "basket")
              for name in ["alphabet_soup", "cream_cheese", "basket"]}
    (out / "detections.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({"task": sim.task_language, "detected": result, "accounting": ledger.summary()}))
finally:
    sim.env.close()
