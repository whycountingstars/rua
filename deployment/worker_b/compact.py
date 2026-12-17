import argparse
import json
import os
import sys
import time
from pathlib import Path

import httpx
import yaml

ROOT = Path("D:/RUA_Local")


def configure(out):
    rpent = ROOT / "external/RPent"
    values = dict(
        RPENT_ROOT=str(rpent),
        RPENT_REPO_ROOT=str(rpent),
        LIBERO_TYPE="pro",
        ROBOT_PLATFORM="LIBERO",
        MUJOCO_GL="wgl",
        PYOPENGL_PLATFORM="win32",
        PYTHONUTF8="1",
        OMP_NUM_THREADS="4",
        OPENBLAS_NUM_THREADS="4",
        MKL_NUM_THREADS="4",
    )
    os.environ.update(values)
    paths = [
        ROOT / ".venv/Lib/site-packages",
        ROOT / "src",
        rpent,
        ROOT / "external/LIBERO-PRO",
        ROOT / "external/LIBERO",
    ]
    sys.path[:0] = [str(p) for p in paths]
    os.environ["PYTHONPATH"] = os.pathsep.join(map(str, paths))
    config = out / "libero_config"
    config.mkdir()
    os.environ["LIBERO_CONFIG_PATH"] = str(config)
    package = ROOT / "external/LIBERO-PRO/liberopro/liberopro"
    cfg = {
        "benchmark_root": package.as_posix(),
        "bddl_files": (package / "bddl_files").as_posix(),
        "init_states": (package / "init_files").as_posix(),
        "assets": (package / "assets").as_posix(),
        "datasets": (out / "datasets").as_posix(),
    }
    (config / "config.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
    from rpent.robots.components.env_client_base import BaseEnvClient

    BaseEnvClient._TIMEOUT_S = {**BaseEnvClient._TIMEOUT_S, "env.reset": 480.0}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.absolute()
    out.mkdir(parents=True, exist_ok=False)
    configure(out)
    from pyrualean._backend import Ledger
    from pyrualean.arms import ArmToolkit
    from pyrualean.hosts.common import RpentBackend, stop_all
    from pyrualean.hosts.rpent_libero import Cell, boot, dump_card
    from pyrualean.libero import LiberoRobot
    from pyrualean.openai_runtime import run_openai_agent

    ledger = Ledger()
    toolkit, daemons = None, []
    report = dict(
        scope="Real 4B supplied-pixel read-only roundtrip, not visual localization",
        status="starting",
        identity_verified=False,
        actions_allowed=False,
    )
    start = time.perf_counter()
    try:
        toolkit, daemons = boot(
            Cell("libero_object_swap", 0, 0, max_episode_steps=40),
            out,
            env_only=True,
            sam3_enabled=False,
        )
        dump_card(toolkit, Cell("libero_object_swap", 0, 0), out)

        class ReadOnlyBackend(RpentBackend):
            def execute_tool(self, name, input_dict):
                if name not in {"view_env_state", "back_project"}:
                    raise ValueError("Read-only B smoke refuses: " + name)
                return super().execute_tool(name, input_dict)

        class ReadOnlyRobot(LiberoRobot):
            def _reported_success(self):
                return bool(self.done)

        robo = ReadOnlyRobot(ReadOnlyBackend(toolkit), ledger=ledger)
        arm = ArmToolkit(
            robo,
            arm="cells",
            workspace=out / "workspace",
            max_turns=2,
            images="none",
            feedback="pure",
        )
        prompt = (
            "Read-only supplied-pixel API test. This is not autonomous visual localization. "
            "First call python with: s=robo.state(); "
            'p=robo.back_project(450,430,camera="agentview",resolution="high",step=s.step); '
            "print(s.step,p.world_xyz). Do not import modules or call actions. "
            "Read the actual printed result. Then call finish with status success only if the "
            "measurement was returned; summary must include the measured xyz in world metres, "
            "frame step, camera agentview, supplied pixel row 450 col 430, and object identity "
            "unverified. Task success and holding are not evaluated."
        )
        with httpx.Client(trust_env=False) as client:

            def transport(url, body, timeout_s):
                response = client.post(url, json=body, timeout=timeout_s)
                try:
                    payload = response.json()
                except ValueError:
                    payload = response.text
                return response.status_code, payload

            generation = run_openai_agent(
                prompt,
                [],
                arm,
                model="DAGroup-PKU/PyRUA-Lean-Coder-v0.1-4B",
                base_url="http://127.0.0.1:18839/v1",
                api_key=None,
                max_turns=2,
                budget_s=120,
                out_dir=out,
                max_tokens=384,
                tool_choice="required",
                temperature=0,
                extra_body={"chat_template_kwargs": {"enable_thinking": False}},
                retries=0,
                transport=transport,
            )
        report.update(
            status=generation["status"],
            generation=generation,
            finish=arm.finish,
            env_steps=ledger.env_steps(),
            environment_success=bool(toolkit.solved()),
            turns=arm.turns,
        )
        report["passed"] = bool(arm.finish) and ledger.env_steps() == 0
    except Exception as exc:
        report.update(status="failed", passed=False, error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        stop_all(toolkit, daemons)
        ledger.write_jsonl(out / "calls.jsonl")
        report["wall_s"] = time.perf_counter() - start
        (out / "result.json").write_text(
            json.dumps(report, indent=2, default=str), encoding="utf-8"
        )
        print(json.dumps(report, default=str), flush=True)


if __name__ == "__main__":
    main()
