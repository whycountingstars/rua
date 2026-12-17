"""Explicit original coder delegation on a real scene; no VLA and no motion requested."""

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import httpx

os.environ.setdefault("RUA_LOCAL_ROOT", "D:/RUA_Local")
sys.path.insert(0, str(Path(__file__).absolute().parents[1]))
from local_env import ROOT, configure  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--compact-role", action="store_true")
    args = parser.parse_args()
    configure()
    from pyrualean._backend import Ledger
    from pyrualean.arms import ArmToolkit
    from pyrualean.coder import CoderConfig, CoderPlannerToolkit
    from pyrualean.hosts.common import RpentBackend, stop_all
    from pyrualean.hosts.rpent_libero import Cell, boot, dump_card
    from pyrualean.libero import LiberoRobot
    from pyrualean.openai_runtime import run_openai_agent

    config = json.loads((ROOT / "deployment/config.json").read_text())
    prefix = "coder_compact_" if args.compact_role else "coder_delegate_"
    out = ROOT / "runs" / (prefix + datetime.now().strftime("%Y%m%d_%H%M%S"))
    out.mkdir(parents=True)
    toolkit, daemons = None, []
    http_client = None
    ledger = Ledger()
    report = {
        "scope": (
            "Original unscoped 4B code worker, read-only request; "
            "not task success or savings evaluation"
        ),
        "status": "starting",
    }
    start = time.perf_counter()
    try:
        toolkit, daemons = boot(
            Cell(config["suite"], config["task"], config["seed"], max_episode_steps=40),
            out,
            env_only=True,
            sam3_enabled=False,
        )
        dump_card(toolkit, Cell(config["suite"], config["task"], config["seed"]), out)

        class ReadOnlyBackend(RpentBackend):
            def execute_tool(self, name, input_dict):
                if name not in {"view_env_state", "back_project"}:
                    raise ValueError("Read-only smoke refuses primitive: " + name)
                return super().execute_tool(name, input_dict)

        robo = LiberoRobot(ReadOnlyBackend(toolkit), ledger=ledger)
        if args.compact_role:
            # This endpoint is reached through a local SSH tunnel. Inheriting
            # system proxies can send loopback requests to an unrelated proxy.
            http_client = httpx.Client(trust_env=False)

            def local_transport(url, body, timeout_s):
                response = http_client.post(url, json=body, timeout=timeout_s)
                try:
                    payload = response.json()
                except ValueError:
                    payload = response.text
                return response.status_code, payload

            # The generic OpenAI loop expects this private success accessor;
            # the legacy LiberoRobot exposes the native flag as done instead.
            robo._reported_success = lambda: bool(robo.done)
            arm = ArmToolkit(
                robo, arm="cells", workspace=out / "workspace", max_turns=2, images="on-demand"
            )
            prompt = (
                "Read-only API roundtrip test; the target pixel is provided, so this is NOT "
                "a test of autonomous visual localization. SAM3 is disabled. "
                "Use python tool with this exact API: s=robo.state(); "
                'p=robo.back_project(450,430,camera="agentview",resolution="high",step=s.step); '
                "print(s.step,p.world_xyz). These are visible surface coordinates in world metres. "
                "Do not call any action or import any module. Then call finish with an accurate "
                "summary including the measured coordinates and that object identity "
                "is not verified. Do not claim holding or task completion. "
                "The task is to measure one supplied pixel."
            )
            generation = run_openai_agent(
                prompt,
                [],
                arm,
                model="DAGroup-PKU/PyRUA-Lean-Coder-v0.1-4B",
                base_url=os.environ.get("CODER_BASE_URL", "http://127.0.0.1:18829/v1"),
                api_key=None,
                max_turns=2,
                budget_s=90,
                out_dir=out,
                max_tokens=384,
                tool_choice="required",
                temperature=0,
                extra_body={"chat_template_kwargs": {"enable_thinking": False}},
                retries=0,
                transport=local_transport,
            )
            report.update(
                status=generation["status"],
                generation=generation,
                finish=arm.finish,
                scope="Compact read-only role, supplied pixel, real 4B and local PRO tools",
                env_steps=ledger.env_steps(),
                environment_success=bool(toolkit.solved()),
            )
            return
        arm = CoderPlannerToolkit(
            robo,
            coder=CoderConfig(
                os.environ.get("CODER_BASE_URL", "http://127.0.0.1:18829/v1"),
                max_cells=2,
                budget_s=150,
                thinking=False,
            ),
            out_dir=out,
            arm="cells",
            workspace=out / "workspace",
            max_turns=2,
            images="on-demand",
        )
        arm.policy_deadline = time.perf_counter() + 155
        result = arm.execute_tool(
            "coder_4b",
            {
                "subgoal": (
                    "Read-only observation. Do not move the robot, change the gripper, "
                    "or invoke any action primitive. SAM3/segment is unavailable. "
                    "In agentview_high the blue/yellow soup can is near row 450,col 430. "
                    "Inspect the images and use back_project on a visible pixel of that can. "
                    "Report the measured surface xyz and whether identity is uncertain. "
                    "No grasp or task-success claims."
                ),
                "success_condition": (
                    "One grounded visible-surface measurement with "
                    "frame/camera provenance, no motion."
                ),
            },
        )
        report.update(
            status="returned",
            result=result.result,
            delegations=arm.delegations,
            env_steps=ledger.env_steps(),
            environment_success=bool(toolkit.solved()),
        )
        if ledger.env_steps() != 0:
            report["read_only_violation"] = True
    except Exception as exc:
        report.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        if http_client is not None:
            http_client.close()
        stop_all(toolkit, daemons)
        ledger.write_jsonl(out / "calls.jsonl")
        report["wall_s"] = time.perf_counter() - start
        (out / "result.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(report, ensure_ascii=False, indent=2))
        print("OUTPUT", out)


if __name__ == "__main__":
    main()
