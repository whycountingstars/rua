import hashlib
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).absolute().parents[2]


def main():
    out = ROOT / "runs/A_benchmark_20261204_package10_review"
    out.mkdir(exist_ok=False)
    first = ROOT / "runs/A_benchmark_20261204_package10_robosuite"
    second = ROOT / "runs/A_benchmark_20261204_package10_libero90"
    a = json.loads((first / "results.json").read_text())
    b = json.loads((second / "results.json").read_text())
    cards = []
    checks = []
    for result in a:
        folder = first / result["env"]
        if result["status"] != "passed":
            continue
        for view in result["views"]:
            path = folder / view["rgb"]
            rgb = np.asarray(Image.open(path).convert("RGB"))
            checks.append(
                dict(
                    source=str(path.relative_to(ROOT)),
                    sha_ok=hashlib.sha256(rgb.tobytes()).hexdigest() == view["pixel_sha256"],
                    width=rgb.shape[1],
                    height=rgb.shape[0],
                )
            )
        cards.append((result["env"], folder / "agentview.png", "robosuite_native"))
    for result in b:
        folder = second / (result["case_id"] + "_s43")
        if result["status"] != "passed":
            continue
        for camera, expected in result["images"].items():
            path = folder / "inputs" / (result["case_id"] + "_" + camera + "_f000000.png")
            rgb = np.asarray(Image.open(path).convert("RGB"))
            checks.append(
                dict(
                    source=str(path.relative_to(ROOT)),
                    sha_ok=hashlib.sha256(rgb.tobytes()).hexdigest() == expected,
                    width=rgb.shape[1],
                    height=rgb.shape[0],
                )
            )
        cards.append(
            (
                result["case_id"],
                folder / "inputs" / (result["case_id"] + "_agentview_f000000.png"),
                "LIBERO90",
            )
        )
    gallery = Image.new("RGB", (1600, math.ceil(len(cards) / 5) * 360), "#172532")
    draw = ImageDraw.Draw(gallery)
    for index, (name, path, family) in enumerate(cards):
        x, y = (index % 5) * 320, (index // 5) * 360
        gallery.paste(Image.open(path).resize((312, 312)), (x + 4, y + 4))
        draw.text((x + 8, y + 320), name, fill="white")
        draw.text((x + 8, y + 338), family, fill="#b4d5c9")
    gallery.save(out / "task_gallery.png")
    profile = json.loads((ROOT / "deployment/hybrid/profile.json").read_text())
    summary = dict(
        families=["robosuite_native", "LIBERO90"],
        same_physics_engine=True,
        passed_preflights=sum(r["status"] == "passed" for r in a + b),
        total_preflights=len(a + b),
        image_checks=checks,
        image_binding_errors=[r for r in checks if not r["sha_ok"]],
        robosuite_simulation_deltas_s=[r.get("simulation_delta_s") for r in a],
        libero90_simulation_deltas_s=[r.get("action_advanced_sim_s") for r in b],
        task_success_episodes_completed=0,
        model_calls=0,
        limitations=[
            "No language/4B inference in preflight",
            "New native object classes are outside existing locator contract",
            "Milk carton naming overlap does not prove visual domain transfer",
            "Native tasks lack official language labels; authored task descriptions used",
            "Single seed per environment, no full official benchmark result",
        ],
        previous_locator_profile_sha256=hashlib.sha256(
            (ROOT / "deployment/hybrid/profile.json").read_bytes()
        ).hexdigest(),
        previous_locator_ready_for_new_native_family=False,
        previous_controller_scope=profile["scope"],
    )
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "image_checks"}, indent=2))


if __name__ == "__main__":
    main()
