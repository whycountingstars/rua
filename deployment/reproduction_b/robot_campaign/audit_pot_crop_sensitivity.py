import argparse
import hashlib
import json
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str((args.source / "runtime").resolve()))
    import numpy as np
    import perception_frozen as pf
    import validate
    from PIL import Image

    code = args.source / "frozen_skills/move_can_pot_d885e5/perception.py"
    source = code.read_text("utf-8")
    original = validate.load_perception(source, pf.world_points)
    rows = []
    for seed in (110001, 110002, 110003):
        directory = next(args.inputs.glob(f"campaign/evidence/*__{seed}__a1/observation_00"))
        rgb = np.asarray(Image.open(directory / "rgb.png").convert("RGB"))
        depth = np.load(directory / "depth_mm.npy", allow_pickle=False)
        calibration = json.loads((directory / "calibration.json").read_bytes())
        base, table_z = original(rgb, depth, calibration)
        world = pf.world_points(depth, calibration)
        selected = (
            (np.hypot(world[..., 0], world[..., 1]) < 0.15)
            & (world[..., 2] > table_z + 0.015)
            & (world[..., 2] < table_z + 0.3)
        )
        cases = []
        for displacement in (0.0, -0.06, 0.06):
            synthetic = world.copy()
            synthetic[..., 1][selected] += displacement
            detect = validate.load_perception(source, lambda *_, synthetic=synthetic: synthetic)
            components, measured_table = detect(rgb, depth, calibration)
            pot = components[1]
            estimated = pot["position_world"][1] - base[1]["position_world"][1]
            cases.append(
                dict(
                    synthetic_y_displacement=displacement,
                    estimated_component_y_delta=estimated,
                    estimation_error=estimated - displacement,
                    original_point_count=int(selected.sum()),
                    retained_point_count=pot["point_count"],
                    pot_found=pot["found"],
                    can_component_exact=components[0] == base[0],
                    table_estimate_exact=measured_table == table_z,
                    zero_shift_output_exact=components == base if displacement == 0 else None,
                )
            )
        rows.append(
            dict(
                seed=seed,
                inputs_sha256={
                    name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
                    for name in ("rgb.png", "depth_mm.npy", "calibration.json")
                },
                original_pot_component=base[1],
                cases=cases,
            )
        )
    result = dict(
        scope="synthetic_translation_of_already_selected_visible_surface_points_only",
        source_sha256=hashlib.sha256(code.read_bytes()).hexdigest(),
        rows=rows,
        clip_instance_created=pf._CLIP is not None,
        limitations=[
            "Not a rendered displaced scene; no changed occlusion, pixels or background exposure",
            "Selected central foreground is not a simulator-truth object segmentation",
            "Neither native success nor real sensor displacement accuracy measured",
            "Shows fixed crop sensitivity only; no release gate or threshold selected",
        ],
    )
    (args.out / "review.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps([dict(seed=x["seed"], cases=x["cases"]) for x in rows]))


if __name__ == "__main__":
    main()
