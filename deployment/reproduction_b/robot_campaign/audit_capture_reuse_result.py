import argparse
import hashlib
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_bytes())


def lines(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line.strip()]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--pixels", type=Path)
    parser.add_argument("--head-capture", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    checks = []

    def check(name, value):
        checks.append(dict(name=name, passed=bool(value)))

    treatment = "head_capture" if args.head_capture else "capture_reuse"
    run_name = treatment + "_development_v1"
    root = args.snapshot / run_name
    plan = read(root / "plan.json")
    check("three_development_cases", [x["seed"] for x in plan["cases"]] == [110001, 110002, 110003])
    check("development_only", plan["development_only"] is True)
    check("no_combined_treatments", plan["treatments"] == ["original", treatment])
    receipts = lines(root / f"{treatment}/move_can_pot_d885e5/campaign/{treatment}_calls.jsonl")
    check("one_receipt_per_case", len(receipts) == 3)
    cases = []
    for index, seed in enumerate((110001, 110002, 110003)):
        variants = {}
        for arm in ("original", treatment):
            campaign = root / arm / "move_can_pot_d885e5/campaign"
            paths = list((campaign / "evidence").glob(f"*__{seed}__a1"))
            check(f"one_first_attempt:{arm}:{seed}", len(paths) == 1)
            evidence = paths[0]
            episode = read(evidence / "episode.json")
            calls = lines(evidence / "calls.jsonl")
            check(f"native_success:{arm}:{seed}", episode["official_success"] is True)
            check(f"no_infrastructure_failure:{arm}:{seed}", episode["infra_failure"] is False)
            check(f"single_observe:{arm}:{seed}", sum(x["method"] == "observe" for x in calls) == 1)
            variants[arm] = dict(
                episode=episode,
                calls=calls,
                calibration=read(evidence / "observation_00/calibration.json"),
                relative_evidence=evidence.relative_to(args.snapshot).as_posix(),
            )
        original, candidate = variants["original"], variants[treatment]
        check(f"all_calls_exact:{seed}", original["calls"] == candidate["calls"])
        check(f"calibration_exact:{seed}", original["calibration"] == candidate["calibration"])
        check(
            f"layout_exact:{seed}",
            original["episode"]["layout_sha256"] == candidate["episode"]["layout_sha256"],
        )
        receipt = receipts[index]
        if args.head_capture:
            check(
                f"head_only_acquisition_receipt:{seed}",
                receipt["acquired_camera_names"] == ["head_camera"]
                and receipt["cache_used"] is False
                and receipt["original_update_render_unmodified"] is True
                and receipt["methods"]
                == dict.fromkeys(("update_picture", "get_rgb", "get_depth", "get_config"), 1),
            )
        else:
            check(
                f"readback_reduced:{seed}", receipt["requests"] == 2 and receipt["readbacks"] == 1
            )
        check(
            f"wrapper_identity:{seed}",
            receipt["wrapper_source_sha256"] == plan["source_hashes"][treatment + "_entry.py"],
        )
        pixels = None
        if args.pixels:
            import numpy as np
            from PIL import Image

            arrays = {}
            for arm, item in variants.items():
                directory = args.pixels / item["relative_evidence"] / "observation_00"
                arrays[arm] = dict(
                    rgb=np.asarray(Image.open(directory / "rgb.png").convert("RGB")),
                    depth=np.load(directory / "depth_mm.npy", allow_pickle=False),
                )
            pixels = {}
            for kind in ("rgb", "depth"):
                left, right = arrays["original"][kind], arrays[treatment][kind]
                equal = left.dtype == right.dtype and left.shape == right.shape
                equal = equal and np.array_equal(left, right)
                check(f"actual_pixels_exact:{kind}:{seed}", equal)
                digest = hashlib.sha256(right.tobytes()).hexdigest()
                check(
                    f"candidate_receipt_pixels:{kind}:{seed}", digest == receipt[kind + "_sha256"]
                )
                pixels[kind] = dict(
                    equal=equal, shape=list(right.shape), dtype=str(right.dtype), sha256=digest
                )
        cases.append(dict(seed=seed, receipt=receipt, actual_pixels=pixels))
    audit = read(args.audit)
    cost = audit["paired_full_process_costs"][run_name + "/original/move_can_pot_d885e5"]
    check("complete_successful_trace_cost_gate", cost["qualified_equal_success_speed_comparison"])
    result = dict(
        scope="actual_three_development_pairs_not_held_out",
        checks=checks,
        all_checks_passed=all(x["passed"] for x in checks),
        actual_pixel_equality="checked"
        if args.pixels
        else "unknown_missing_original_and_candidate_array_files",
        cases=cases,
        full_process_costs=cost,
        limitation=(
            "Small observed timing delta is not a stable speed advantage; "
            "no unseen-layout conclusion"
        ),
    )
    (args.out / "review.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(
        json.dumps(
            dict(
                checks=len(checks),
                all_checks_passed=result["all_checks_passed"],
                pixels=result["actual_pixel_equality"],
            )
        )
    )


if __name__ == "__main__":
    main()
