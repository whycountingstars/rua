import argparse
import hashlib
import json
import sys
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np
from agent_tools import AgentVlaDispatcher
from execution import consume_chunk
from occlusion import projected_gripper_overlap
from routing import HandoffRouter, Observation, RoutingConfig
from simulation import LocalSimulation

ROOT = Path(__file__).absolute().parents[2]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["hybrid", "vla_only", "approach_only"], required=True)
    parser.add_argument("--suite", default="libero_object_swap")
    parser.add_argument("--task", type=int, default=0)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--target", required=True)
    parser.add_argument("--vla-endpoint", default="http://127.0.0.1:18927")
    parser.add_argument("--locator-endpoint", default="http://127.0.0.1:18847")
    parser.add_argument("--onnx", type=Path)
    parser.add_argument("--onnx-sha")
    parser.add_argument("--max-steps", type=int, default=600)
    parser.add_argument("--max-vla-chunks", type=int, default=60)
    parser.add_argument("--budget-s", type=float, default=240)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out = args.out.absolute()
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "images").mkdir()
    (args.out / "source").mkdir()
    for path in Path(__file__).parent.glob("*.py"):
        (args.out / "source" / path.name).write_bytes(path.read_bytes())
    config = RoutingConfig()
    (args.out / "plan.json").write_text(
        json.dumps(
            dict(
                args={k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()},
                routing=asdict(config),
                truth_for_control=False,
                scope=(
                    "Development simulation episode; no real robot. "
                    "Scripted bounded approach and agent-dispatched frozen VLA"
                ),
                sources={
                    p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in (args.out / "source").glob("*.py")
                },
            ),
            indent=2,
        )
    )
    report = dict(
        status="starting",
        mode=args.mode,
        environment_success=False,
        vla_calls=0,
        perception_calls=0,
        planner_model_calls=0,
        worker4b_calls=0,
        llm_tokens=0,
        truth_for_control=False,
        vla_enabled=args.mode != "approach_only",
    )
    simulation, rpc = None, None
    decisions, perceptions, vla_calls, receipts = [], [], [], []
    boot_start = time.monotonic()
    control_start = None
    try:
        simulation = LocalSimulation(args.suite, args.task, args.seed, args.max_steps, args.out)
        report.update(
            initial_pixel_sha256=simulation.initial_digest,
            initial_state=simulation.initial_state,
            task_language=simulation.task_language,
            boot_s=time.monotonic() - boot_start,
        )
        from rpent.robots.components.pi05_vla_client import Pi05VLAClient
        from rpent.utils.rpc import make_rpc_client

        if args.mode != "approach_only":
            rpc = make_rpc_client(args.vla_endpoint, enable_sessions=False)
            rpc.call("healthz", timeout_s=5)
            vla = Pi05VLAClient(rpc, embodiment="libero")
        locator = None
        if args.mode != "vla_only":
            if args.onnx:
                from onnx_locator import OnnxLocator

                locator = OnnxLocator(
                    args.onnx, args.onnx_sha, ROOT / "runs/A_hybrid_20261204_ort_deps"
                )
            else:
                from locator_client import LocatorClient

                locator = LocatorClient(
                    args.locator_endpoint,
                    "4615791bb0f968069855bc951c1951c2fe805e3fbb3f47fa969c35cf8913ff13",
                )
        sys.path.insert(0, str(ROOT / "deployment/perception"))
        from segmentation_locator import TargetQuery, resolve_detection

        query = TargetQuery(args.target, args.target.rsplit("_", 1)[0])
        inventory = list(simulation.env.env.objects_dict)
        category_instances = [
            name for name in inventory if name.rsplit("_", 1)[0] == query.category
        ]
        if args.mode != "vla_only" and (
            len(category_instances) != 1 or args.target not in category_instances
        ):
            raise ValueError("Hybrid pilot requires a unique target category in scene inventory")
        router = HandoffRouter(args.out.name, args.target, config)
        control_start = time.monotonic()

        def run_vla(event):
            start_step = simulation.steps
            for _ in range(args.max_vla_chunks - len(vla_calls)):
                if (
                    simulation.success
                    or simulation.steps >= args.max_steps
                    or time.monotonic() - control_start >= args.budget_s
                ):
                    break
                obs = simulation.vla_observation()
                started = time.monotonic()
                actions = np.asarray(vla.predict(obs, options={"mode": "eval"}))
                predicted = time.monotonic()
                if actions.ndim != 2 or actions.shape[1] != 7 or not np.isfinite(actions).all():
                    raise ValueError("Invalid VLA chunk")

                def can_execute():
                    current_request = (
                        args.mode == "vla_only" or router.active == event["request_id"]
                    )
                    return (
                        current_request
                        and not simulation.success
                        and simulation.steps < args.max_steps
                        and time.monotonic() - control_start < args.budget_s
                    )

                execution = consume_chunk(actions, lambda a: simulation.step(a, "vla"), can_execute)
                row = dict(
                    index=len(vla_calls),
                    request_id=event["request_id"],
                    predicted_shape=list(actions.shape),
                    **execution,
                    rpc_s=predicted - started,
                    action_s=time.monotonic() - predicted,
                    env_step=simulation.steps,
                    native_success=simulation.success,
                    observation_sha256=hashlib.sha256(obs["main_images"].tobytes()).hexdigest(),
                )
                vla_calls.append(row)
                (args.out / "vla_calls.jsonl").write_text(
                    "".join(json.dumps(r) + "\n" for r in vla_calls)
                )
                print("VLA_CHUNK", json.dumps(row), flush=True)
            return dict(
                chunks=len(vla_calls),
                steps=simulation.steps - start_step,
                native_success=simulation.success,
            )

        dispatcher = AgentVlaDispatcher(run_vla, lambda: bool(simulation.success))
        if args.mode == "vla_only":
            run_vla(dict(request_id="baseline-vla-only"))
        else:
            for _ in range(80):
                if (
                    simulation.success
                    or simulation.steps >= args.max_steps
                    or time.monotonic() - control_start >= args.budget_s
                ):
                    break
                capture = simulation.capture()
                frame_id = f"{args.out.name}_{simulation.steps}"
                prediction = locator.observe(capture["rgb"], frame_id, capture["captured_s"])
                chosen = resolve_detection(prediction["detections"], query, config.min_confidence)
                point = None
                if chosen is not None:
                    x, y = chosen["anchor_xy"]
                    z = float(capture["depth"][y, x])
                    if np.isfinite(z) and z > 0:
                        ray = np.linalg.solve(capture["intrinsic"], [x, y, 1]) * z
                        point = (capture["cam2world"] @ np.r_[ray, 1])[:3]
                evidence = dict(arm_overlap=False, evidence="none")
                if router.last_seen:
                    evidence = projected_gripper_overlap(
                        router.last_seen.surface_world_m,
                        capture["eef_world_m"],
                        capture["intrinsic"],
                        capture["cam2world"],
                        640,
                        640,
                    )
                obs = Observation(
                    args.out.name,
                    simulation.steps,
                    args.target,
                    capture["captured_s"],
                    time.monotonic(),
                    tuple(capture["eef_world_m"]),
                    None if point is None else tuple(point),
                    0 if chosen is None else chosen["confidence"],
                    point is not None,
                    chosen is not None,
                    pixel_sha256=prediction["pixel_sha256"],
                    arm_overlap=evidence["arm_overlap"],
                    occlusion_evidence=evidence["evidence"],
                )
                route_start = time.monotonic()
                decision = router.update(obs)
                decision["routing_s"] = time.monotonic() - route_start
                decisions.append(decision)
                perceptions.append(prediction)
                from PIL import Image

                Image.fromarray(capture["rgb"]).save(
                    args.out / "images" / f"{simulation.steps:06}.png"
                )
                print("DECISION", json.dumps(decision), flush=True)
                if decision["request_vla"]:
                    if args.mode == "approach_only":
                        report["handoff_ready"] = True
                        break
                    receipt = dispatcher.handle(decision, router)
                    receipts.append(receipt)
                    break
                if decision["actionable"]:
                    simulation.approach(decision["waypoint_world_m"])
                elif decision["reason"] == "confirm_target":
                    simulation.step([0, 0, 0, 0, 0, 0, -1], "confirmation")
                else:
                    report["stop_reason"] = decision["reason"]
                    break
        report.update(
            status="completed",
            environment_success=bool(simulation.success),
            env_steps=simulation.steps,
            vla_calls=len(vla_calls),
            perception_calls=len(perceptions),
            agent_handoffs=len(receipts),
            control_s=time.monotonic() - control_start,
            successes_source="native LIBERO check_success",
            vla_rpc_s=sum(v["rpc_s"] for v in vla_calls),
            vla_action_s=sum(v["action_s"] for v in vla_calls),
            perception_pipeline_s=sum(p["model_pipeline_s"] for p in perceptions),
            perception_rpc_s=sum(p["rpc_s"] for p in perceptions),
        )
    except Exception as exc:
        report.update(
            status="failed",
            error=f"{type(exc).__name__}: {exc}",
            vla_calls=len(vla_calls),
            perception_calls=len(perceptions),
        )
        if simulation:
            report.update(environment_success=bool(simulation.success), env_steps=simulation.steps)
        raise
    finally:
        report["total_wall_s"] = time.monotonic() - boot_start
        for name, values in [
            ("decisions", decisions),
            ("perceptions", perceptions),
            ("agent_receipts", receipts),
        ]:
            (args.out / f"{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in values))
        if simulation:
            simulation.close()
        if rpc:
            rpc.close()
        (args.out / "result.json").write_text(json.dumps(report, indent=2))
        print("RESULT", json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
