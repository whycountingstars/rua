import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).absolute().parents[2]


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")


def worker(plan, case_id, seed, out):
    os.environ["RUA_LOCAL_ROOT"] = "D:/RUA_Local"
    sys.path.insert(0, str(ROOT / "deployment"))
    sys.path.insert(0, str(ROOT / "deployment/perception"))
    import numpy as np
    import yaml
    from local_env import configure

    configure()
    config = out / "libero_config"
    config.mkdir()
    source = ROOT / "deployment/libero_config/config.yaml"
    (config / "config.yaml").write_text(
        yaml.safe_dump(yaml.safe_load(source.read_text())), encoding="utf-8"
    )
    os.environ["LIBERO_CONFIG_PATH"] = str(config)
    from collect import capture
    from liberopro.liberopro import benchmark
    from liberopro.liberopro.envs import OffScreenRenderEnv

    case = next(c for c in plan["tasks"] if c["case_id"] == case_id)
    result = dict(case_id=case_id, seed=seed, status="failed", phase="reset")
    env = None
    started = time.perf_counter()
    try:
        suite = benchmark.get_benchmark(case["suite"])()
        states = suite.get_task_init_states(case["task"])
        init = np.asarray(states[seed % len(states)])
        env = OffScreenRenderEnv(
            bddl_file_name=suite.get_task_bddl_file_path(case["task"]),
            camera_heights=256,
            camera_widths=256,
            camera_depths=True,
            horizon=40,
            ignore_done=True,
        )
        env.seed(seed)
        env.reset()
        obs = env.set_init_state(init)
        for _ in range(15):
            obs, _, _, _ = env.step([0, 0, 0, 0, 0, 0, -1])
        reset_s = time.perf_counter() - started
        result["phase"] = "render"
        targets = sorted(env.env.objects_dict)
        rows = []
        render_started = time.perf_counter()
        before = float(env.sim.data.time)
        for camera in ("agentview", "robot0_eye_in_hand"):
            rows.extend(capture(env, obs, camera, 640, out, case_id, case["split_group"], targets))
        write(out / "scoring_manifest.json", rows)
        positions = {
            name: env.sim.data.body_xpos[env.env.obj_body_id[name]].tolist()
            for name in targets
            if name in env.env.obj_body_id
        }
        write(
            out / "scoring_scene.json",
            dict(
                object_positions_world_m=positions,
                native_success=bool(env.check_success()),
                warning="Scoring only; never pass this file to the model",
            ),
        )
        render_s = time.perf_counter() - render_started
        action_started = time.perf_counter()
        _, _, done, _ = env.step([0, 0, 0, 0, 0, 0, -1])
        result.update(
            status="passed",
            phase="complete",
            reset_settle_s=reset_s,
            dual_render_and_scoring_io_s=render_s,
            neutral_action_s=time.perf_counter() - action_started,
            neutral_actions=1,
            reset_settle_actions=15,
            action_advanced_sim_s=float(env.sim.data.time) - before,
            done=bool(done),
            native_success_after_action=bool(env.check_success()),
            init_state_sha256=hashlib.sha256(init.tobytes()).hexdigest(),
            layout_sha256=hashlib.sha256(
                json.dumps(positions, sort_keys=True).encode()
            ).hexdigest(),
            images={r["input"]["camera"]: r["input"]["pixel_sha256"] for r in rows},
            task_language=suite.get_task(case["task"]).language,
        )
    except Exception:
        result["error"] = traceback.format_exc()
    finally:
        if env is not None:
            env.close()
        result["worker_s"] = time.perf_counter() - started
        write(out / "result.json", result)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--case")
    parser.add_argument("--seed", type=int)
    args = parser.parse_args()
    if os.name == "nt" and not sys.executable.isascii():
        parser.error("Run with D:/RUA_Local/.venv/Scripts/python.exe to keep asset paths ASCII")
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    if args.case:
        worker(plan, args.case, args.seed, args.out)
        return
    args.out.mkdir(parents=True, exist_ok=False)
    write(args.out / "plan.json", plan)
    results = []
    for case in plan["tasks"]:
        for seed in case["seeds"]:
            out = args.out / f"{case['case_id']}_s{seed}"
            out.mkdir()
            for name in ("inputs", "labels", "previews"):
                (out / name).mkdir()
            command = [
                sys.executable,
                str(Path(__file__).absolute()),
                "--plan",
                str(args.plan.absolute()),
                "--out",
                str(out.absolute()),
                "--case",
                case["case_id"],
                "--seed",
                str(seed),
            ]
            try:
                with (out / "worker.log").open("w", encoding="utf-8") as log:
                    process = subprocess.run(
                        command,
                        stdout=log,
                        stderr=subprocess.STDOUT,
                        timeout=180,
                        env={**os.environ, "PYTHONUTF8": "1"},
                    )
                if not (out / "result.json").exists():
                    write(out / "result.json", dict(status="failed", returncode=process.returncode))
            except subprocess.TimeoutExpired:
                write(out / "result.json", dict(status="failed", error="worker timeout 180s"))
            result = json.loads((out / "result.json").read_text(encoding="utf-8"))
            result.update(case_id=case["case_id"], seed=seed)
            results.append(result)
            write(args.out / "results.json", results)
            print(
                json.dumps(dict(case_id=case["case_id"], seed=seed, status=result["status"])),
                flush=True,
            )


if __name__ == "__main__":
    main()
