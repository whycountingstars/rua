import concurrent.futures
import json
from pathlib import Path

from resource_probe import probe_node

out = Path(__file__).absolute().parents[3] / "runs/A_current_vision_sim_20261209_v1"
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
    result = dict(executor.map(probe_node, ["200", "207"]))
(out / "alternate_nodes.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
print(json.dumps(result), flush=True)
