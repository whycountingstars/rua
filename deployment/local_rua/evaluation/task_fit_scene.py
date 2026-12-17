import argparse
import hashlib
import json
import random
import sys
from pathlib import Path

ROOT = Path("D:/RUA_Local")
sys.path.insert(0, str(ROOT / "deployment/local_rua/runtime"))
import numpy as np  # noqa: E402
from current_vision_episode import LocalSimulation, VisionBridge  # noqa: E402
from model_wait_ledger import ModelWaitLedger  # noqa: E402


def evaluation_masks(sim, captured, out, prediction):
    raw = sim.env.sim.render(width=640, height=640, camera_name="agentview", segmentation=True)
    mask = np.ascontiguousarray(raw[::-1])
    np.save(out / "segmentation_evaluation_only.npy", mask)
    model = sim.env.sim.model
    objects = sim.env.env.obj_body_id

    def owner(xy):
        x, y = np.rint(xy).astype(int)
        if not (0 <= x < 640 and 0 <= y < 640):
            return None
        kind, geom = mask[y, x]
        if kind != 5 or not 0 <= geom < model.ngeom:
            return None
        body = int(model.geom_bodyid[geom])
        ancestors = set()
        while body > 0:
            ancestors.add(body)
            body = int(model.body_parentid[body])
        return next((name for name, root in objects.items() if root in ancestors), None)

    records = []
    for row in prediction["parents"]:
        x1, y1, x2, y2 = row["bbox_xyxy"]
        xy = [(x1 + x2) / 2, (y1 + y2) / 2]
        records.append(dict(kind="parent_box_center", prediction=row, xy=xy, instance=owner(xy)))
    for row in prediction["parts"]:
        records.append(
            dict(
                kind="part_point",
                prediction=row,
                xy=row["point_xy"],
                instance=owner(row["point_xy"]),
            )
        )
    values = sim.env.env.parsed_problem["goal_state"]
    report = {
        "evaluation_only": True,
        "sent_to_vision": False,
        "objects": objects,
        "goal_predicates": values,
        "initial_goal_values": [bool(sim.env.env._eval_predicate(g)) for g in values],
        "point_object_instance": records,
        "note": "Object identity only; no part-specific ground truth",
    }
    (out / "scoring_evaluation_only.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", required=True)
    parser.add_argument("--task", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    ledger = ModelWaitLedger(args.out / "model_wait.jsonl", episode_id=args.out.name)
    random.seed(0)
    np.random.seed(0)
    sim = None
    result = {
        "suite": args.suite,
        "task": args.task,
        "seed": 0,
        "status": "starting",
        "policy_episode": False,
        "scene_probe_only": True,
    }
    try:
        import robosuite.models

        robosuite.models.assets_root = str(ROOT / ".venv/Lib/site-packages/robosuite/models/assets")
        sim = LocalSimulation(args.suite, args.task, 0, 50, args.out)
        bridge = VisionBridge(args.out / "current_vision", ledger, "http://127.0.0.1:18772")
        capture, prediction = bridge.observe(sim)
        result.update(
            status="rendered_and_inferred",
            language=sim.task_language,
            state_sha256=hashlib.sha256(sim.env.sim.get_state().flatten().tobytes()).hexdigest(),
            initial_pixels_sha256=sim.initial_digest,
            initial_native_success=bool(sim.env.check_success()),
            parents=prediction["parents"],
            parts=prediction["parts"],
            model_s=prediction["model_pipeline_s"],
            client_s=prediction["client_s"],
        )
        try:
            scoring = evaluation_masks(sim, capture, args.out, prediction)
            result["initial_goal_values_evaluation_only"] = scoring["initial_goal_values"]
        except Exception as exc:
            import traceback

            (args.out / "scoring_error.txt").write_text(traceback.format_exc(), encoding="utf-8")
            result["scoring_error"] = f"{type(exc).__name__}: {exc}"
    except Exception as exc:
        import traceback

        (args.out / "error_traceback.txt").write_text(traceback.format_exc(), encoding="utf-8")
        result.update(status="error", error=f"{type(exc).__name__}: {exc}")
    finally:
        if sim:
            sim.close()
        result["accounting"] = ledger.summary()
        (args.out / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
