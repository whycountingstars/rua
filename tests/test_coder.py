"""Delegation keeps the live robot shared and the two model conversations separate."""

from __future__ import annotations

import json
import time
import pytest

import httpx

from pyrualean.coder import CoderConfig, CoderPlannerToolkit


def _measured_anchor(worker, xyz, *, query="requested object"):
    from pyrualean.libero import Segment
    worker.robo.segment = lambda prompt=None, *, point=None, camera="agentview", step=-1, min_score=.2: Segment(
        True, tuple(xyz), .8, [10, 20, 30, 40], camera, step, None, None)
    result = worker.execute_tool("measure_objects", {"targets": [{"description": query}]})
    return next(row["current"]["sample_id"] for row in result.result["scene_evidence"] if row["query"] == query)


def test_coder_executes_on_live_robot_and_returns_only_the_handoff(robo, backend, tmp_path, monkeypatch):
    seen = []
    replies = iter([
        ("python", {"code": "print(robo.task, robo.state().task); robo.show('wrist')"}),
        ("python", {"code": "robo.move_to([0.05, -0.10, 0.60])"}),
        ("finish", {"status": "success", "summary": "Reached the waypoint."}),
    ])

    def post(client, url, *, json: dict, timeout):
        seen.append(json)
        name, args = next(replies)
        return httpx.Response(200, json={"choices": [{"message": {"tool_calls": [{
            "id": f"call_{len(seen)}",
            "type": "function",
            "function": {"name": name, "arguments": encode(args)},
        }]}}], "usage": {"prompt_tokens": 12345, "completion_tokens": 20}})

    encode = json.dumps
    monkeypatch.setattr(httpx.Client, "post", post)
    top = CoderPlannerToolkit(
        robo,
        coder=CoderConfig("http://localhost:18629/v1", 2, 10),
        out_dir=tmp_path,
        arm="cells",
        workspace=tmp_path / "planner",
        max_turns=2,
    )
    top.policy_deadline = time.perf_counter() + 30
    assert [tool["name"] for tool in top.get_tools_spec()] == ["python", "finish", "coder_4b"]
    assert robo.state().task == backend.TASK
    subgoal = "Approach the left bowl."
    response = top.execute_tool("coder_4b", {
        "subgoal": subgoal,
        "success_condition": "Gripper is at the waypoint.",
        "target_xyz": [0.05, -0.10, 0.60],
        "context": backend.TASK,
    })

    assert response.result == {
        "status": "reported_success",
        "environment_terminated": False,
        "summary": "Reached the waypoint.",
        "observed_state": {
            "step": robo.state().step,
            "eef_pos": [0.05, -0.10, 0.60],
            "eef_quat": list(robo.state().eef_quat),
            "gripper_opening": 0.08,
        },
    }
    assert response.images == [] and top.finish is None
    assert not backend.solved() and not backend.cancelled
    assert len([part for part in seen[0]["messages"][0]["content"] if part["type"] == "image_url"]) == 2
    assert [spec["function"]["name"] for spec in seen[0]["tools"]] == ["python", "finish"]
    transcript = (tmp_path / "delegations/001/messages.json").read_text()
    assert backend.TASK not in transcript
    assert f"{subgoal} {subgoal}" in transcript
    assert "12345" not in encode(top.delegations)
    assert any(call.tool == "move_to" for call in robo._ledger.records)
    assert robo._current_state().eef_pos == (0.05, -0.10, 0.60)
    assert robo.task == backend.TASK
    assert top.execute_tool("python", {"code": "robo.state().eef_pos"}).result["value"] == "(0.05, -0.1, 0.6)"
    assert "budget exhausted" in top.execute_tool("python", {"code": "1"}).result["error"]


def test_coder_cell_timeout_yields_control_without_stopping_parent(robo, backend, tmp_path, monkeypatch):
    def post(client, url, *, json, timeout):
        return httpx.Response(200, json={"choices": [{"message": {"tool_calls": [{
            "id": "call_loop",
            "type": "function",
            "function": {
                "name": "python",
                "arguments": '{"code":"while True: pass"}',
            },
        }]}}]})

    monkeypatch.setattr(httpx.Client, "post", post)
    top = CoderPlannerToolkit(
        robo,
        coder=CoderConfig("http://localhost:18629/v1", 1, 1),
        out_dir=tmp_path,
        arm="cells",
        workspace=tmp_path / "planner",
    )
    top.policy_deadline = time.perf_counter() + 10
    response = top.execute_tool("coder_4b", {"subgoal": "Inspect the bowl", "success_condition": "Found it"})
    assert response.result["status"] == "subgoal_timeout"
    assert not backend.cancelled
    assert top.execute_tool("python", {"code": "42"}).result["value"] == "42"



def test_coder_can_finish_from_python_without_ending_parent(robo, backend, tmp_path, monkeypatch):
    requests = []

    def post(client, url, *, json, timeout):
        requests.append(json)
        code = "print('target_xyz=[0.05,-0.10,0.44]'); finish('success', 'Located the target.')"
        return httpx.Response(200, json={"choices": [{"message": {"tool_calls": [{
            "id": "call_report",
            "type": "function",
            "function": {"name": "python", "arguments": encode({"code": code})},
        }]}}]})

    encode = json.dumps
    monkeypatch.setattr(httpx.Client, "post", post)
    top = CoderPlannerToolkit(
        robo,
        coder=CoderConfig("http://localhost:18629/v1", 2, 10),
        out_dir=tmp_path,
        arm="cells",
        workspace=tmp_path / "planner",
    )
    top.policy_deadline = time.perf_counter() + 20
    from jsonschema import validate

    request = {"subgoal": f"For the task {backend.TASK}, locate the left bowl only. "
               + "Report coordinates and uncertainty. " * 20}
    schema = next(t["input_schema"] for t in top.get_tools_spec() if t["name"] == "coder_4b")
    validate(request, schema)
    response = top.execute_tool("coder_4b", request)
    assert len(requests) == 1
    assert requests[0]["chat_template_kwargs"] == {"enable_thinking": True}
    assert response.result["summary"] == "Located the target."
    assert response.result["status"] == "reported_success"
    assert top.finish is None and not backend.cancelled and not backend.solved()


def test_coder_timeout_preserves_the_last_python_output(robo, backend, tmp_path, monkeypatch):
    def run(prompt, images, worker, **kwargs):
        worker.execute_tool("python", {"code": "robo.move_to([0.05,-0.10,0.60]); print('Measured target_xyz=[0.05,-0.10,0.44]')"})
        return {"status": "timeout"}

    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(
        robo,
        coder=CoderConfig("http://localhost:18629/v1", 2, 10),
        out_dir=tmp_path,
        arm="cells",
        workspace=tmp_path / "planner",
    )
    top.policy_deadline = time.perf_counter() + 20
    response = top.execute_tool("coder_4b", {"subgoal": "Locate the left bowl."})
    assert response.result["status"] == "subgoal_timeout"
    assert response.result["last_output"] == "Measured target_xyz=[0.05,-0.10,0.44]"
    assert response.result["observed_state"]["eef_pos"] == [0.05, -0.10, 0.60]
    assert not response.images and not backend.cancelled
    assert top.execute_tool("python", {"code": "21 * 2"}).result["value"] == "42"


def test_coder_cell_limit_preserves_measurement_and_parent_budget(robo, backend, tmp_path, monkeypatch):
    def run(prompt, images, worker, **kwargs):
        worker.execute_tool("python", {"code": "print('target_xyz=[0.05,-0.10,0.44]')"})
        blocked = worker.execute_tool("python", {"code": "print('must not execute')"})
        assert "Coder cell budget" in blocked.result["error"]
        assert "episode is over" not in blocked.result["error"]
        return {"status": "completed"}

    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(
        robo,
        coder=CoderConfig("http://localhost:18629/v1", 1, 10),
        out_dir=tmp_path,
        arm="cells",
        workspace=tmp_path / "planner",
        max_turns=2,
    )
    top.policy_deadline = time.perf_counter() + 20
    response = top.execute_tool("coder_4b", {"subgoal": "Locate the bowl."})
    assert response.result["status"] == "subgoal_cell_limit"
    assert response.result["last_output"] == "target_xyz=[0.05,-0.10,0.44]"
    assert "last_error" not in response.result
    assert top.finish is None and not backend.cancelled and not backend.solved()
    assert top.execute_tool("python", {"code": "42"}).result["value"] == "42"


def test_coder_completion_claim_does_not_replace_actual_handoff_state(robo, backend, tmp_path, monkeypatch):
    initial = list(robo.state().eef_pos)

    def run(prompt, images, worker, **kwargs):
        worker.execute_tool("python", {"code": "robo.move_to([0.8,0.8,0.6])"})
        worker.execute_tool("finish", {"status": "success", "summary": "Reached [0.8,0.8,0.6]."})
        return {"status": "completed"}

    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 2, 10),
                              out_dir=tmp_path, arm="cells", workspace=tmp_path / "planner")
    top.policy_deadline = time.perf_counter() + 20
    response = top.execute_tool("coder_4b", {"subgoal": "Approach the target."})
    assert response.result["status"] == "reported_success"
    assert response.result["observed_state"]["eef_pos"] == initial
    assert response.result["observed_state"] == top.delegations[0]["observed_state"]
    assert not backend.solved() and top.finish is None
    assert top.execute_tool("python", {"code": "42"}).result["value"] == "42"


def test_handoff_observation_error_preserves_worker_report(robo, backend, tmp_path, monkeypatch):
    def unavailable(*args, **kwargs):
        raise RuntimeError("unavailable")

    def run(prompt, images, worker, **kwargs):
        worker.execute_tool("finish", {"status": "stuck", "summary": "Target not visible."})
        monkeypatch.setattr(robo, "state", unavailable)
        return {"status": "completed"}

    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 2, 10),
                              out_dir=tmp_path, arm="cells", workspace=tmp_path / "planner")
    top.policy_deadline = time.perf_counter() + 20
    response = top.execute_tool("coder_4b", {"subgoal": "Locate the target."})
    assert response.result["status"] == "reported_stuck"
    assert response.result["summary"] == "Target not visible."
    assert response.result["observation_error"] == "RuntimeError"
    assert "observed_state" not in response.result
    assert not backend.cancelled and top.finish is None


def test_scoped_observation_after_contact_uses_one_planner_turn(robo, backend, tmp_path, monkeypatch):
    from pyrualean.libero import LiberoRobot, Segment

    def segment(self, prompt, *, point, camera, step, min_score):
        return Segment(True, (0.1, 0.2, 0.9), 0.8, None, camera, step, None, None)

    monkeypatch.setattr(LiberoRobot, "segment", segment)

    def run(prompt, images, worker, **kwargs):
        assert "OBSERVE: read only" in prompt
        assert "BEFORE the action at step 0" in prompt
        assert [path.name for path in images] == ["agentview.png", "wrist.png", "before-agentview.png"]
        blocked = worker.execute_tool("python", {"code": "robo.set_gripper(-1.0)"})
        assert "AttributeError" in blocked.result["exception"]
        worker.execute_tool("python", {"code": "robo.segment('patterned bowl'); robo.segment('receiver plate')"})
        worker.execute_tool("finish", {"status": "success", "summary": "Holding candidate visible."})
        return {"status": "completed"}

    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 2, 10, scoped=True),
                              out_dir=tmp_path, arm="cells", workspace=tmp_path / "planner", max_turns=2)
    top.policy_deadline = time.perf_counter() + 20
    out = top.execute_tool("python", {
        "code": "robo.pi0_pick('bowl')",
        "observe_after": "Compare the post-grasp scene to the previous frame.",
    })
    assert out.result["observation"]["worker_notes"] == "Holding candidate visible."
    assert out.result["observation"]["frame_step"] == 1
    assert out.result["observation"]["before_step"] == 0
    evidence = out.result["observation"]["scene_evidence"]
    assert [row["query"] for row in evidence] == ["patterned bowl", "receiver plate"]
    assert all(row["current"]["step"] == 1 and row["current"]["surface_xyz"] == [0.1, 0.2, 0.9]
               for row in evidence)
    assert top.delegations[0]["embedded"] is True
    assert [r.tool for r in robo._ledger.records if r.stateful] == ["pi0_pick"]
    assert top.execute_tool("python", {"code": "21 * 2"}).result["value"] == "42"
    assert "budget exhausted" in top.execute_tool("python", {"code": "1"}).result["error"]


def test_scoped_travel_preserves_grip_and_uses_one_fixed_route(robo, backend, tmp_path, monkeypatch):
    def run(prompt, images, worker, **kwargs):
        blocked = worker.execute_tool("python", {"code": "robo.pi0_pick('bowl')"})
        assert "AttributeError" in blocked.result["exception"]
        changed = worker.execute_tool("travel_to", {"xyz": [.2, 0, .68]})
        assert "source_sample_id" in changed.result["error"]
        sid = _measured_anchor(worker, [.5, 0, .5])
        route = worker.execute_tool("travel_to", {"source_sample_id": sid, "height_above_source_m": .18})
        assert route.result["travel"]["reached"]
        again = worker.execute_tool("travel_to", {"source_sample_id": sid, "height_above_source_m": .18})
        assert "Only one travel_to" in again.result["error"]
        return {"status": "completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 6, 10, scoped=True), out_dir=tmp_path, arm="cells", workspace=tmp_path/"planner")
    top.policy_deadline = time.perf_counter()+20
    out = top.execute_tool("coder_4b", {"mode":"travel", "grip":"hold", "subgoal":"Find and carry to receiver hover."})
    assert out.result["travel"]["reached"]
    assert out.result["observed_state"]["eef_pos"] == [.5, 0, .68]
    moves = [r for r in robo._ledger.records if r.stateful]
    assert len(moves) == 2
    assert all(r.tool == "move_to" and r.kwargs["gripper"] == 1 for r in moves)


def test_scoped_route_stops_at_failed_waypoint(robo, backend, tmp_path, monkeypatch):
    def run(prompt, images, worker, **kwargs):
        sid = _measured_anchor(worker, [.5, 0, .5])
        worker.execute_tool("travel_to", {"source_sample_id":sid, "height_above_source_m": .18, "travel_z":1.5})
        worker.execute_tool("finish", {"status":"success", "summary":"Claimed success is not a route verdict."})
        return {"status":"completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",3,10,scoped=True),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    out=top.execute_tool("coder_4b",{"mode":"travel","grip":"open","subgoal":"Find and approach object hover."})
    assert not out.result["travel"]["reached"]
    assert out.result["travel"]["final_dist_m"] == .5
    assert len([r for r in robo._ledger.records if r.stateful]) == 1


def test_batch_evidence_pairs_frames_and_reuses_same_read(robo, tmp_path, monkeypatch):
    from pyrualean.libero import LiberoRobot, Segment

    calls = []
    summary = "\n".join(f"{part}: {detail}" for part, detail in (
        ("Source", "The observed bowl is above its previous position, with the interior and rim in view."),
        ("Reference", "The plate is visible with a clear rim and a broad interior surface below the bowl."),
        ("Camera", "Both measurements came from the fixed camera, which also shows the bowl's original support."),
        ("Uncertainty", "The wrist view does not show the contact surfaces clearly enough to confirm the grasp."),
    ))
    assert len(summary) > 320

    def segment(self, prompt, *, point, camera, step, min_score):
        calls.append((prompt, step))
        return Segment(True, (0.1, 0.2, 0.9 + step * 0.1), 0.8, None, camera, step, None, None)

    def run(prompt, images, worker, **kwargs):
        assert "Compare the bowl and locate the receiver." in prompt
        reply = worker.execute_tool("python", {"code": (
            "robo.segment('bowl', step=0)\n"
            "robo.segment('bowl')\n"
            "robo.segment('bowl')\n"
            "robo.segment('plate')\n"
            f"finish('success', {summary!r})"
        )})
        assert not reply.result.get("exception"), reply.result
        return {"status": "completed"}

    monkeypatch.setattr(LiberoRobot, "segment", segment)
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 2, 10, scoped=True),
                              out_dir=tmp_path, arm="cells", workspace=tmp_path / "planner", max_turns=1)
    top.policy_deadline = time.perf_counter() + 20
    out = top.execute_tool("python", {
        "code": "robo.pi0_pick('bowl')",
        "observe_after": "Compare the bowl and locate the receiver.",
    })
    assert out.result["observation"]["worker_notes"] == summary
    bowl, plate = out.result["observation"]["scene_evidence"]
    assert bowl["query"] == "bowl" and bowl["camera"] == "agentview"
    assert bowl["current"]["surface_xyz"] == [0.1, 0.2, 1.0]
    assert bowl["before"]["surface_xyz"] == [0.1, 0.2, 0.9]
    assert bowl["current"]["sample_id"] != bowl["before"]["sample_id"]
    assert "surface_shift_m" not in bowl
    assert "identity_check" in bowl
    assert plate["query"] == "plate" and "before" not in plate
    assert calls == [("bowl", 0), ("bowl", 1), ("plate", 1)]
    assert [r.tool for r in robo._ledger.records if r.stateful] == ["pi0_pick"]
    assert len(top.delegations) == 1 and top.delegations[0]["embedded"]


def test_direct_measurement_shares_frame_cache_and_box_ranges(robo, tmp_path, monkeypatch):
    from pyrualean.libero import LiberoRobot, Segment
    calls = []

    def segment(self, prompt, *, point, camera, step, min_score):
        calls.append((prompt, step))
        return Segment(True, (0.1, 0.2, 0.9), 0.8, [30.2, 60.1, 80.3, 140.4],
                       camera, step, None, None)

    def run(prompt, images, worker, **kwargs):
        result = worker.execute_tool("measure_objects", {"targets":[{"description":"bowl beside plate"},
                                                                  {"description":"plate"}]})
        assert result.result["scene_evidence"][0]["current"]["pixel_rows"] == (60, 141)
        assert result.result["scene_evidence"][0]["current"]["pixel_cols"] == (30, 81)
        worker.execute_tool("finish", {"status":"success","summary":"Two objects measured."})
        return {"status":"completed"}

    monkeypatch.setattr(LiberoRobot, "segment", segment)
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 2, 10, scoped=True),
                              out_dir=tmp_path, arm="cells", workspace=tmp_path/"planner")
    top.policy_deadline = time.perf_counter()+20
    args = {"mode":"observe","subgoal":"Locate the bowl beside the plate."}
    first = top.execute_tool("coder_4b", args)
    second = top.execute_tool("coder_4b", args)
    assert first.result["scene_evidence"] == second.result["scene_evidence"]
    assert calls == [("bowl beside plate", 0), ("plate", 0)]
    assert not [r for r in robo._ledger.records if r.stateful]


def test_lookup_returns_cited_guides_without_images_or_motion(robo, tmp_path, monkeypatch):
    def run(prompt, images, worker, **kwargs):
        assert not images
        assert {t["name"] for t in worker.get_tools_spec()} == {"search_guides","finish"}
        found = worker.execute_tool("search_guides", {"query":"basket release"})
        assert found.result["excerpts"][0]["source"] == "guide.md"
        assert "Release above the basket." in found.result["excerpts"][0]["text"]
        worker.execute_tool("finish", {"status":"success","summary":"Check the guide's release rule."})
        return {"status":"completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    workspace=tmp_path/"planner"
    (workspace/"guides").mkdir(parents=True)
    (workspace/"guides/guide.md").write_text("# Placement\nRelease above the basket.\nInspect afterward.\n")
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 2, 10, scoped=True),
                              out_dir=tmp_path, arm="cells", workspace=workspace)
    top.policy_deadline=time.perf_counter()+20
    result=top.execute_tool("coder_4b", {"mode":"lookup","subgoal":"Find the basket release rule."})
    assert result.result["guide_excerpts"][0]["start_line"] == 1
    assert "summary" not in result.result and result.result["status"] == "lookup_returned"
    assert not [r for r in robo._ledger.records if r.stateful]


def test_repeated_identical_worker_error_yields_with_partial_evidence(robo, tmp_path, monkeypatch):
    def run(prompt, images, worker, **kwargs):
        worker.execute_tool("python", {"code":"undefined_measurement"})
        assert worker.finish is None
        worker.execute_tool("python", {"code":"undefined_measurement"})
        assert worker.finish["status"] == "stuck"
        return {"status":"completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 6, 10, scoped=True),
                              out_dir=tmp_path, arm="cells", workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    result=top.execute_tool("coder_4b", {"mode":"observe","subgoal":"Locate the object."})
    assert result.result["status"] == "reported_stuck"
    assert "repeated error" in result.result["worker_notes"]


def test_coarse_travel_computes_offset_from_measured_anchor(robo, tmp_path, monkeypatch):
    def run(prompt, images, worker, **kwargs):
        sid=_measured_anchor(worker,[.1,0,.6])
        result=worker.execute_tool("python",{"code":f"move=robo.travel_to(source_sample_id={sid!r}, height_above_source_m=.18); print(move.target_xyz)"})
        assert not result.result.get("exception")
        worker.execute_tool("finish",{"status":"success","summary":"Route returned."})
        return {"status":"completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    result=top.execute_tool("coder_4b",{"mode":"travel","grip":"open","subgoal":"Measure source and hover above it."})
    assert result.result["travel"]["target_xyz"] == (.1,0,.78)


@pytest.mark.parametrize("endpoint", [[.2,0,.78], "[.2,0,.78]", None])
def test_scoped_planner_endpoint_rejected_before_inference(robo, backend, tmp_path, monkeypatch, endpoint):
    def run(*args, **kwargs):
        pytest.fail("Invalid known-endpoint handoff must not call worker")
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",6,10,scoped=True),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    result=top.execute_tool("coder_4b",{"mode":"travel","grip":"open","subgoal":"Approach.","target_xyz":endpoint})
    assert "already known move" in result.result["error"]
    assert not [r for r in robo._ledger.records if r.stateful]


def test_guide_excerpt_retains_its_section_scope(tmp_path):
    from pyrualean.evidence import EvidenceBook
    (tmp_path/"guide.md").write_text("# Layout\n## Elevated scene\nUse clearance 0.2 for the basket.\n")
    result=EvidenceBook(tmp_path).search("basket clearance")
    assert result[0]["section"] == ["Layout", "Elevated scene"]
    assert result[0]["start_line"] <= 3 <= result[0]["end_line"]


def test_overlapping_descriptions_are_reported_as_ambiguity():
    from pyrualean.evidence import overlapping_samples
    rows=[
        {"query":"bowl on stove","camera":"agentview",
         "current":{"step":2,"sample_id":"s1","box":[10,20,50,70]}},
        {"query":"bowl on cabinet","camera":"agentview",
         "current":{"step":2,"sample_id":"s2","box":[10,20,50,70]}},
        {"query":"plate","camera":"agentview",
         "current":{"step":2,"sample_id":"s3","box":[100,200,150,270]}}]
    assert overlapping_samples(rows) == [
        {"sample_ids":["s1","s2"],"fact":"Different descriptions resolve to the same image region."}]


def test_direct_travel_tool_keeps_fixed_grip_and_yields_on_constraint(robo, tmp_path, monkeypatch):
    def run(prompt, images, worker, **kwargs):
        sid=_measured_anchor(worker,[.1,0,.6])
        out=worker.execute_tool("travel_to",{"source_sample_id":sid,"height_above_source_m": .18})
        assert out.result["travel"]["target_xyz"] == (.1,0,.78)
        worker.execute_tool("finish",{"status":"success","summary":"Route returned."})
        return {"status":"completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    out=top.execute_tool("coder_4b",{"mode":"travel","grip":"open","subgoal":"Measure and hover above surface."})
    assert out.result["travel"]["grip"] == "open"
    assert not list((tmp_path/"delegations").glob("*/workspace/cell_*.py"))


def test_travel_python_measurement_is_preserved_for_planner(robo, tmp_path, monkeypatch):
    from pyrualean.libero import LiberoRobot, Segment

    def segment(self, prompt, *, point, camera, step, min_score):
        return Segment(True, (0.1, 0.2, 0.6), 0.8, [10, 20, 40, 70],
                       camera, step, None, None)

    def run(prompt, images, worker, **kwargs):
        out = worker.execute_tool("python", {"code": (
            "source = robo.segment('requested source')\n"
            "print(source.world_xyz)\n"
            "finish('success', 'Source measured; no motion needed.')"
        )})
        assert not out.result.get("exception"), out.result
        assert out.result["scene_evidence"][0]["current"]["surface_xyz"] == [0.1, 0.2, 0.6]
        assert out.result["overlapping_descriptions"] == []
        return {"status": "completed"}

    monkeypatch.setattr(LiberoRobot, "segment", segment)
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 2, 10, scoped=True),
                              out_dir=tmp_path, arm="cells", workspace=tmp_path/"planner")
    top.policy_deadline = time.perf_counter() + 20
    out = top.execute_tool("coder_4b", {"mode": "travel", "grip": "open",
                                       "subgoal": "Locate the requested source before deciding travel."})
    sample, = out.result["scene_evidence"]
    assert sample["query"] == "requested source"
    assert sample["current"]["surface_xyz"] == [0.1, 0.2, 0.6]
    assert sample["current"]["step"] == out.result["frame_step"]
    assert sample["current"]["sample_id"]
    assert "travel" not in out.result


def test_scene_delegation_can_return_rules_and_measurements_together(robo, tmp_path, monkeypatch):
    from pyrualean.libero import LiberoRobot, Segment

    def segment(self, prompt, *, point, camera, step, min_score):
        return Segment(True, (0.1, 0.2, 0.6), 0.8, [10, 20, 40, 70],
                       camera, step, None, None)

    def run(prompt, images, worker, **kwargs):
        worker.execute_tool("search_guides", {"query": "coarse waypoint clearance"})
        worker.execute_tool("measure_objects", {"targets": [{"description": "requested source"}]})
        worker.execute_tool("finish", {"status": "success", "summary": "Source measured. Rules returned."})
        return {"status": "completed"}

    monkeypatch.setattr(LiberoRobot, "segment", segment)
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    guides = tmp_path/"planner/guides"; guides.mkdir(parents=True)
    (guides/"generic.md").write_text("# Coarse travel\nMaintain waypoint clearance before contact.\n")
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 2, 10, scoped=True),
                              out_dir=tmp_path, arm="cells", workspace=tmp_path/"planner")
    top.policy_deadline = time.perf_counter() + 20
    out = top.execute_tool("coder_4b", {"mode": "observe", "subgoal": "Locate source and retrieve clearance rule."})
    assert out.result["status"] == "observation_returned"
    assert out.result["scene_evidence"][0]["query"] == "requested source"
    assert out.result["guide_excerpts"][0]["source"] == "generic.md"
    assert "waypoint clearance" in out.result["guide_excerpts"][0]["text"]
    assert len(top.delegations) == 1


def test_python_travel_grip_argument_can_only_match_planner(robo, backend, tmp_path, monkeypatch):
    outputs=[]
    def run(prompt, images, worker, **kwargs):
        sid=_measured_anchor(worker,[.1,0,.52])
        grip=-1 if not outputs else 1
        reply=worker.execute_tool("python",{"code":f"robo.travel_to(source_sample_id={sid!r}, height_above_source_m=.18, gripper={grip})"})
        outputs.append(reply.result)
        if not reply.result.get("exception"):worker.execute_tool("finish",{"status":"success","summary":"Route returned."})
        return {"status":"completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    args={"mode":"travel","grip":"hold","subgoal":"Measure receiver and carry without grip changes."}
    rejected=top.execute_tool("coder_4b",args)
    assert rejected.result["status"] == "reported_stuck"
    assert "ScopeConflict" in outputs[0]["exception"]
    assert not [r for r in robo._ledger.records if r.stateful]
    accepted=top.execute_tool("coder_4b",args)
    assert accepted.result["travel"]["grip"] == "hold"
    assert accepted.result["travel"]["reached"]
    assert all(r.kwargs["gripper"] == 1 for r in robo._ledger.records if r.stateful)


def test_post_action_batch_defaults_to_available_before_frame(robo, tmp_path, monkeypatch):
    from pyrualean.libero import LiberoRobot, Segment
    measured_steps = []

    def segment(self, prompt, *, point, camera, step, min_score):
        measured_steps.append(step)
        return Segment(True, (0.1, 0.2, 0.6 + step * 0.1), 0.8,
                       [10, 20, 40, 70], camera, step, None, None)

    def run(prompt, images, worker, **kwargs):
        reply = worker.execute_tool("measure_objects", {"targets": [{"description": "requested source"}]})
        sample, = reply.result["scene_evidence"]
        assert sample["both_frames_measured"]
        worker.execute_tool("finish", {"status": "success", "summary": "Paired measurements returned; identity still needs judgment."})
        return {"status": "completed"}

    monkeypatch.setattr(LiberoRobot, "segment", segment)
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 2, 10, scoped=True),
                              out_dir=tmp_path, arm="cells", workspace=tmp_path/"planner")
    top.policy_deadline = time.perf_counter() + 20
    out = top.execute_tool("python", {"code": "robo.pi0_pick('requested source')",
                                     "observe_after": "Report whether the source moved."})
    sample, = out.result["observation"]["scene_evidence"]
    assert sample["current"]["step"] == 1 and sample["before"]["step"] == 0
    assert measured_steps == [1, 0]
    assert "held" not in sample and "success" not in sample


def test_worker_import_robo_reuses_the_scoped_facade(robo, tmp_path, monkeypatch):
    def run(prompt, images, worker, **kwargs):
        out = worker.execute_tool("python", {"code": (
            "import robo\nfrom robo import state\n"
            "print(state().task)\n"
            "try:\n    robo.set_gripper(-1)\n"
            "except AttributeError:\n    print('contact unavailable')\n"
        )})
        assert "contact unavailable" in out.result["stdout"]
        assert "Read the requested source." in out.result["stdout"]
        assert not out.result.get("exception")
        blocked = worker.execute_tool("python", {"code": "import os"})
        assert blocked.result.get("exception") or blocked.result.get("error")
        worker.execute_tool("finish", {"status": "success", "summary": "Read-only scope retained."})
        return {"status": "completed"}

    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 3, 10, scoped=True),
                              out_dir=tmp_path, arm="cells", workspace=tmp_path/"planner")
    top.policy_deadline = time.perf_counter() + 20
    out = top.execute_tool("coder_4b", {"mode": "observe", "subgoal": "Read the requested source."})
    assert out.result["status"] == "observation_returned"
    assert not [r for r in robo._ledger.records if r.stateful]


def test_post_action_worker_receives_executed_tools_and_output(robo, tmp_path, monkeypatch):
    def run(prompt, images, worker, **kwargs):
        prefix = "Actual preceding Python execution (tool calls are not object-state proof): "
        feedback = json.loads(prompt.split(prefix, 1)[1].split("\n", 1)[0])
        assert feedback["stateful_tools"] == {"move_to": 1}
        assert "skipped release" in feedback["stdout"]
        worker.execute_tool("finish", {"status": "success",
                                      "summary": "No release tool ran; inspect physical support separately."})
        return {"status": "completed"}

    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 2, 10, scoped=True),
                              out_dir=tmp_path, arm="cells", workspace=tmp_path/"planner")
    top.policy_deadline = time.perf_counter() + 20
    out = top.execute_tool("python", {"code": (
        "robo.move_to([0.1,0,0.7])\n"
        "if False:\n    robo.release()\n"
        "else:\n    print('skipped release')\n"
    ), "observe_after": "After release, is the gripper empty?"})
    assert out.result["observation"]["status"] == "observation_returned"
    assert out.result["stdout"].strip() == "skipped release"


def test_measurement_preview_preserves_original_pixel_coordinates():
    import io
    from PIL import Image
    from pyrualean.evidence import measurement_preview
    image=Image.new("RGB",(64,64),"white");source=io.BytesIO();image.save(source,format="PNG")
    png=measurement_preview(source.getvalue(),[
        {"sample_id":"s1","box":[10,20,40,50],"found":True},
        {"sample_id":"s2","box":[45,45,60,60],"found":False}])
    result=Image.open(io.BytesIO(png))
    assert result.size==(64,64)
    assert result.getpixel((10,30))==(0,255,128)
    assert result.getpixel((45,55))==(255,176,0)
    assert Image.open(io.BytesIO(source.getvalue())).getpixel((10,30))==(255,255,255)


def test_worker_previews_are_bounded_and_not_forwarded_to_planner(robo, tmp_path, monkeypatch):
    import io
    from PIL import Image
    from pyrualean.libero import LiberoRobot, Segment
    image=Image.new("RGB",(64,64),"white");out=io.BytesIO();image.save(out,format="PNG")

    def segment(self,prompt,*,point,camera,step,min_score):
        return Segment(True,(0.1,0.2,0.6),0.8,[10,20,40,50],camera,step,None,None)

    def run(prompt,images,worker,**kwargs):
        assert "inspect the returned boxes" in prompt
        for query,count in [("source",1),("source",0),("other source",1),("third source",0)]:
            result=worker.execute_tool("measure_objects",{"targets":[{"description":query}]})
            assert len(result.images)==count
            if count:
                view=Image.open(io.BytesIO(result.images[0]))
                assert view.size==(64,64) and view.getpixel((10,30))==(0,255,128)
        worker.execute_tool("finish",{"status":"success","summary":"Observed candidates; no action."})
        return {"status":"completed"}

    monkeypatch.setattr(LiberoRobot,"segment",segment)
    monkeypatch.setattr(LiberoRobot,"artifact",lambda self,name,step=-1:out.getvalue())
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True),
                            out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    result=top.execute_tool("coder_4b",{"mode":"observe","subgoal":"Locate requested source."})
    assert result.images==[]
    assert "measurement_previews" not in result.result
    assert not [r for r in robo._ledger.records if r.stateful]


@pytest.mark.parametrize("finish_expression", ["finish", "robo.finish"])
def test_first_measurement_cell_cannot_finish_before_visual_feedback(robo, tmp_path, monkeypatch, finish_expression):
    import io
    from PIL import Image
    from pyrualean.libero import LiberoRobot, Segment
    image=Image.new("RGB",(64,64),"white");png=io.BytesIO();image.save(png,format="PNG")

    def segment(self,prompt,*,point,camera,step,min_score):
        return Segment(False,None,0.1,[10,20,40,50],camera,step,None,None)

    def run(prompt,images,worker,**kwargs):
        reply=worker.execute_tool("python",{"code":
            "candidate=robo.segment('requested source'); "+finish_expression+"('failure','Source not found.')"})
        assert worker.finish is None
        assert reply.result["review_required"] and len(reply.images)==1
        worker.execute_tool("finish",{"status":"failure","summary":"Reviewed candidate; still uncertain."})
        assert worker.finish["status"]=="failure"
        return {"status":"completed"}

    monkeypatch.setattr(LiberoRobot,"segment",segment)
    monkeypatch.setattr(LiberoRobot,"artifact",lambda self,name,step=-1:png.getvalue())
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True),
                            out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    out=top.execute_tool("coder_4b",{"mode":"observe","subgoal":"Locate source."})
    assert out.result["status"]=="reported_failure"
    assert out.images==[] and not [r for r in robo._ledger.records if r.stateful]


def test_point_measurement_accepts_label_without_using_it_as_prompt(robo, tmp_path, monkeypatch):
    from pyrualean.libero import LiberoRobot, Segment
    calls=[]
    def segment(self,prompt,*,point,camera,step,min_score):
        calls.append((prompt,point,step))
        assert prompt is None and point==[45,60]
        return Segment(True,(0.1,0.2,0.9),0.8,[40,30,80,70],camera,step,None,None)
    def run(prompt,images,worker,**kwargs):
        out=worker.execute_tool("measure_objects",{"targets":[{"description":"requested object","point":[45,60],"selector":"point"}]})
        assert out.result["unresolved"]==[]
        assert out.result["scene_evidence"][0]["query"]=="point (45, 60)"
        assert out.result["scene_evidence"][0]["current"]["surface_xyz"]==[0.1,0.2,0.9]
        worker.execute_tool("finish",{"status":"success","summary":"Point measured; identity still needs visual review."})
        return {"status":"completed"}
    monkeypatch.setattr(LiberoRobot,"segment",segment)
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True),
                            out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    top.execute_tool("coder_4b",{"mode":"observe","subgoal":"Locate requested object."})
    assert calls==[(None,[45,60],0)]
    assert not [r for r in robo._ledger.records if r.stateful]


def test_current_pixel_is_not_reused_for_before_image(robo, tmp_path, monkeypatch):
    from pyrualean.libero import LiberoRobot, Segment
    calls=[]
    def segment(self,prompt,*,point,camera,step,min_score):
        calls.append((prompt,point,step))
        return Segment(True,(0.1,0.2,0.9),0.8,[40,30,80,70],camera,step,None,None)
    def run(prompt,images,worker,**kwargs):
        out=worker.execute_tool("measure_objects",{"targets":[{"point":[45,60]}],"compare_before":True})
        row=out.result["scene_evidence"][0]
        assert "current" in row and "before" not in row
        assert row["both_frames_measured"] is False
        assert out.result["unresolved"][0]["frame_step"]==0
        worker.execute_tool("finish",{"status":"success","summary":"Current point measured; before identity unavailable."})
        return {"status":"completed"}
    monkeypatch.setattr(LiberoRobot,"segment",segment)
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True),
                            out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    top.execute_tool("python",{"code":"robo.pi0_pick('object')","observe_after":"Compare the specific object."})
    assert calls==[(None,[45,60],1)]
    assert [r.tool for r in robo._ledger.records if r.stateful]==["pi0_pick"]


@pytest.mark.parametrize("args",[
    {"targets":[{"description":"source","step":0}]},
    {"targets":[{"description":"source"}],"step":0},
    {"targets":[{"description":"source"}],"compare_before":"false"},
])
def test_batch_measurement_never_silently_ignores_frame_arguments(robo, tmp_path, monkeypatch, args):
    from pyrualean.libero import LiberoRobot
    def segment(*a,**kw):
        raise AssertionError("An unsupported frame request must not produce a current-frame measurement.")
    def run(prompt,images,worker,**kwargs):
        reply=worker.execute_tool("measure_objects",args)
        assert reply.result.get("error") or reply.result.get("unresolved")
        assert not reply.result.get("scene_evidence")
        worker.execute_tool("finish",{"status":"failure","summary":"Frame request needs correction; no evidence measured."})
        return {"status":"completed"}
    monkeypatch.setattr(LiberoRobot,"segment",segment)
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True),
                            out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    top.execute_tool("coder_4b",{"mode":"observe","subgoal":"Locate the source in the requested frame."})
    assert not [r for r in robo._ledger.records if r.stateful]


def test_numeric_evidence_is_read_only_frame_tagged_and_forwarded_on_failure(robo,tmp_path,monkeypatch):
    import io
    import numpy as np
    from PIL import Image
    from pyrualean.libero import LiberoRobot
    image=Image.new("RGB",(2,2),"white");png=io.BytesIO();image.save(png,format="PNG")
    world=np.array([[[1,2,3],[3,4,5]],[[5,6,7],[7,8,9]]],dtype=float);calls=[]
    def world_map(self,camera="agentview",*,resolution="high",step=-1):
        calls.append((camera,resolution,step));return world
    def run(prompt,images,worker,**kwargs):
        assert "measure_regions" in {t["name"] for t in worker.get_tools_spec()}
        reply=worker.execute_tool("measure_regions",{"regions":[{"label":"candidate","rows":[0,2],"cols":[0,2]},
                                                                  {"label":"unknown before","frame":"before","rows":[0,2],"cols":[0,2]}]})
        assert len(reply.result["numeric_evidence"])==1 and len(reply.result["unresolved"])==1
        r=reply.result["numeric_evidence"][0]
        assert r["step"]==0 and r["camera"]=="agentview" and r["requested_labels"]==["candidate"]
        assert len(reply.images)==1
        worker.execute_tool("finish",{"status":"failure","summary":"Region measured; semantic identity not verified."})
        return {"status":"completed"}
    monkeypatch.setattr(LiberoRobot,"world_map",world_map)
    monkeypatch.setattr(LiberoRobot,"artifact",lambda *a,**kw:png.getvalue())
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    out=top.execute_tool("coder_4b",{"mode":"observe","subgoal":"Report raw surface statistics for the candidate."})
    assert out.result["status"]=="reported_failure" and out.result["numeric_evidence"][0]["axis_quantiles_xyz_m"]["p50"]==[4,5,6]
    assert not out.images and calls==[("agentview","high",0)]
    assert not [r for r in robo._ledger.records if r.stateful]


def test_unknown_travel_argument_cannot_be_silently_ignored(robo,tmp_path,monkeypatch):
    def run(prompt,images,worker,**kwargs):
        out=worker.execute_tool("travel_to",{"xyz":[0.1,0.2,0.3],"gripper":1.0})
        assert "unknown" in out.result["error"] and "gripper" in out.result["error"]
        worker.execute_tool("finish",{"status":"failure","summary":"Invalid argument, no motion attempted."})
        return {"status":"completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    top.execute_tool("coder_4b",{"mode":"travel","grip":"open","subgoal":"Approach without changing grip."})
    assert not [r for r in robo._ledger.records if r.stateful]


def test_text_description_is_not_silently_overridden_by_a_guessed_point(robo,tmp_path,monkeypatch):
    from pyrualean.libero import LiberoRobot,Segment
    calls=[]
    def segment(self,prompt,*,point,camera,step,min_score):
        calls.append((prompt,point));return Segment(True,(.1,.2,.3),.8,[10,20,30,40],camera,step,None,None)
    def run(prompt,images,worker,**kwargs):
        out=worker.execute_tool("measure_objects",{"targets":[{"description":"requested object","point":[1,2]}]})
        assert out.result["selections"][0]["point_hint_unused"] is True
        assert out.result["scene_evidence"][0]["query"]=="requested object"
        worker.execute_tool("finish",{"status":"success","summary":"Text-grounded sample returned."});return {"status":"completed"}
    monkeypatch.setattr(LiberoRobot,"segment",segment);monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20;top.execute_tool("coder_4b",{"mode":"observe","subgoal":"Locate the requested object."})
    assert calls==[("requested object",None)] and not [r for r in robo._ledger.records if r.stateful]


def test_numeric_sample_reference_fixes_frame_and_bounds(robo,tmp_path,monkeypatch):
    import numpy as np
    from pyrualean.libero import LiberoRobot,Segment
    def segment(self,prompt,*,point,camera,step,min_score):return Segment(True,(1,2,3),.8,[0,0,2,2],camera,step,None,None)
    monkeypatch.setattr(LiberoRobot,"segment",segment)
    monkeypatch.setattr(LiberoRobot,"world_map",lambda *a,**kw:np.ones((2,2,3)))
    def run(prompt,images,worker,**kwargs):
        measured=worker.execute_tool("measure_objects",{"targets":[{"description":"requested object"}]})
        sid=measured.result["scene_evidence"][0]["current"]["sample_id"]
        out=worker.execute_tool("measure_regions",{"regions":[{"sample_id":sid}]})
        value=out.result["numeric_evidence"][0]
        assert value["source_sample_id"]==sid and value["source_query"]=="requested object" and value["step"]==0
        assert value["pixel_rows"]==[0,2] and value["pixel_cols"]==[0,2]
        bad=worker.execute_tool("measure_regions",{"regions":[{"sample_id":sid,"frame":"before"}]})
        assert bad.result["unresolved"] and "override" in bad.result["unresolved"][0]["error"]
        stale=worker.execute_tool("measure_regions",{"regions":[{"sample_id":"s999"}]})
        assert stale.result["unresolved"] and len(stale.result["numeric_evidence"])==1
        worker.execute_tool("finish",{"status":"success","summary":"Recorded sample statistics, identity remains a visual judgment."});return {"status":"completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20;top.execute_tool("coder_4b",{"mode":"observe","subgoal":"Measure the grounded sample."})
    assert not [r for r in robo._ledger.records if r.stateful]


@pytest.mark.parametrize("python_call", [False, True])
def test_worker_copied_xyz_cannot_move_without_measurement(robo, tmp_path, monkeypatch, python_call):
    def run(prompt, images, worker, **kwargs):
        out = worker.execute_tool("python", {"code": "robo.travel_to([0.1,0,0.78])"}) if python_call else worker.execute_tool("travel_to", {"xyz": [0.1,0,0.78]})
        assert worker.finish is None  # An argument correction belongs to the worker.
        assert any(term in str(out.result) for term in ["source_sample_id", "height_above_source_m"])
        worker.execute_tool("python", {"code": "robo.travel_to([0.1,0,0.78])"}) if python_call else worker.execute_tool("travel_to", {"xyz": [0.1,0,0.78]})
        assert worker.finish["status"] == "stuck"  # Repeating the same error yields.
        return {"status": "completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 2, 10, scoped=True), out_dir=tmp_path, arm="cells", workspace=tmp_path/"planner")
    top.policy_deadline = time.perf_counter()+20
    out = top.execute_tool("coder_4b", {"mode":"travel", "grip":"open", "subgoal":"Find and approach the requested object."})
    assert out.result["status"] == "reported_stuck"
    assert not [r for r in robo._ledger.records if r.stateful]


@pytest.mark.parametrize("python_call", [False, True])
def test_travel_uses_actual_current_sample_anchor(robo, tmp_path, monkeypatch, python_call):
    from pyrualean.libero import LiberoRobot, Segment
    def segment(self, prompt, *, point, camera, step, min_score):
        return Segment(True, (.123456, .012345, .60), .8, [10,20,30,40], camera, step, None, None)
    def run(prompt, images, worker, **kwargs):
        first = worker.execute_tool("measure_objects", {"targets":[{"description":"requested object"}]})
        sid = first.result["scene_evidence"][0]["current"]["sample_id"]
        out = worker.execute_tool("python", {"code": f"robo.travel_to(source_sample_id={sid!r}, height_above_source_m=.18)"}) if python_call else worker.execute_tool("travel_to", {"source_sample_id":sid, "height_above_source_m": .18})
        assert not out.result.get("exception") and not out.result.get("error"), out.result
        worker.execute_tool("finish", {"status":"success", "summary":"Route returned; contact remains for planner."})
        return {"status":"completed"}
    monkeypatch.setattr(LiberoRobot, "segment", segment)
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 3, 10, scoped=True), out_dir=tmp_path, arm="cells", workspace=tmp_path/"planner")
    top.policy_deadline = time.perf_counter()+20
    out = top.execute_tool("coder_4b", {"mode":"travel", "grip":"open", "subgoal":"Approach above the requested object."})
    assert out.result["travel"]["source_sample_id"] == "s1"
    assert out.result["travel"]["target_xyz"] == (.123456,.012345,.78)
    assert out.result["travel"]["reached"]
    assert all(r.tool == "move_to" and r.kwargs["gripper"] == -1 for r in robo._ledger.records if r.stateful)


@pytest.mark.parametrize("invalid", ["unknown", "before", "not_found", "copied_xyz"])
def test_uncertain_sample_travel_yields_before_motion(robo, tmp_path, monkeypatch, invalid):
    from pyrualean.libero import LiberoRobot, Segment
    from pyrualean.coder import _SubgoalRobot, ScopeConflict
    from pyrualean.evidence import EvidenceBook
    evidence = EvidenceBook()
    worker = _SubgoalRobot(robo, "Find an instance", time.perf_counter()+20, mode="travel", grip="open", evidence=evidence)
    worker._evidence_frames = (0, 1)
    entries = [("requested bowl", 1 if invalid == "before" else 0)]
    for query, step in entries:
        key = (query, None, "agentview", step, .2)
        segment = Segment(invalid != "not_found", (.1,0,.6), .8, [10,20,30,40], "agentview", step, None, None)
        worker._segment_cache[key] = segment
        evidence.record(key, segment)
    # Source validation must remain independent of the compact six-row report.
    for index in range(7):
        key = (f"unrelated {index}", None, "agentview", 0, .2)
        segment = Segment(True, (.2,0,.6), .8, [100+index*30,20,120+index*30,40], "agentview", 0, None, None)
        worker._segment_cache[key] = segment
        evidence.record(key, segment)
    kwargs = {"source_sample_id": "missing" if invalid == "unknown" else "s1", "height_above_source_m":.18}
    if invalid == "copied_xyz":
        kwargs["xyz"] = [.1,0,.6]
    with pytest.raises(TypeError if invalid == "copied_xyz" else ValueError if invalid in {"unknown", "before"} else ScopeConflict):
        worker.travel_to(**kwargs)
    assert not [r for r in robo._ledger.records if r.stateful]


def test_travel_source_is_retained_in_bounded_planner_report(robo):
    from pyrualean.libero import Segment
    from pyrualean.coder import _SubgoalRobot
    from pyrualean.evidence import EvidenceBook
    worker = _SubgoalRobot(robo, "Approach an object", time.perf_counter()+20, mode="travel", grip="open", evidence=EvidenceBook())
    worker._evidence_frames = (0,None)
    for index in range(8):
        key = (f"object {index}", None, "agentview", 0, .2)
        segment = Segment(True, (.1,0,.6), .8, [index*30,20,20+index*30,40], "agentview", 0, None, None)
        worker._segment_cache[key] = segment
        worker._evidence.record(key, segment)
    worker.travel_to(source_sample_id="s1", height_above_source_m=.18)
    report = worker._evidence_receipt()
    assert len(report) == 6 and any(r.get("before", {}).get("sample_id") == "s1" for r in report)
    assert all("current" not in r for r in report)  # Entry-frame anchors are not fresh observations.


@pytest.mark.parametrize("mode", ["observe", "lookup"])
def test_specialized_prompt_retains_planner_requested_output(robo, tmp_path, monkeypatch, mode):
    request = "Return measured surface-height quantiles, or explicitly unknown when unmeasured."
    def run(prompt, images, worker, **kwargs):
        assert request in prompt
        assert "Inspect the requested region" in prompt
        assert f"eef_pos={robo.state().eef_pos}" in prompt
        assert f"gripper_opening={robo.state().gripper_opening}" in prompt
        assert robo.task not in prompt  # Do not inject the benchmark's full task.
        worker.execute_tool("finish", {"status":"success", "summary":"Unknown surface height; no measurement available."})
        return {"status":"completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 2, 10, scoped=True), out_dir=tmp_path, arm="cells", workspace=tmp_path/"planner")
    top.policy_deadline = time.perf_counter()+20
    top.execute_tool("coder_4b", {"mode":mode, "subgoal":"Inspect the requested region", "success_condition":request})


@pytest.mark.parametrize("python_call", [False, True])
def test_worker_repairs_travel_argument_without_a_planner_handoff(robo, tmp_path, monkeypatch, python_call):
    from pyrualean.libero import LiberoRobot, Segment
    def segment(self, prompt, *, point, camera, step, min_score):
        return Segment(True, (.1,0,.6), .8, [10,20,30,40], camera, step, None, None)
    def run(prompt, images, worker, **kwargs):
        measured = worker.execute_tool("measure_objects", {"targets":[{"description":"requested object"}]})
        sid = measured.result["scene_evidence"][0]["current"]["sample_id"]
        bad = worker.execute_tool("python", {"code": f"robo.travel_to([.1,0,.6], source_sample_id={sid!r})"}) if python_call else worker.execute_tool("travel_to", {"xyz":[.1,0,.6],"source_sample_id":sid})
        assert worker.finish is None and (bad.result.get("error") or bad.result.get("exception"))
        good = worker.execute_tool("python", {"code": f"robo.travel_to(source_sample_id={sid!r}, height_above_source_m=.18)"}) if python_call else worker.execute_tool("travel_to", {"source_sample_id":sid,"height_above_source_m": .18})
        assert not good.result.get("error") and not good.result.get("exception")
        worker.execute_tool("finish", {"status":"success","summary":"Corrected argument; route returned."})
        return {"status":"completed"}
    monkeypatch.setattr(LiberoRobot,"segment",segment)
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 3, 10, scoped=True), out_dir=tmp_path, arm="cells", workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    out=top.execute_tool("coder_4b",{"mode":"travel","grip":"open","subgoal":"Find and approach above the requested object."})
    assert out.result["travel"]["reached"] and len(top.delegations)==1


@pytest.mark.parametrize("python_call", [False, True])
def test_overlap_evidence_is_not_an_automatic_semantic_veto(robo, tmp_path, monkeypatch, python_call):
    from pyrualean.libero import LiberoRobot, Segment
    def segment(self, prompt, *, point, camera, step, min_score):
        return Segment(True, (.1,0,.6), .8, [10,20,30,40], camera, step, None, None)
    def run(prompt, images, worker, **kwargs):
        measured=worker.execute_tool("measure_objects", {"targets":[{"description":"requested red cup"},{"description":"red handled cup"}]})
        assert measured.result["overlapping_descriptions"]
        sid=measured.result["scene_evidence"][0]["current"]["sample_id"]
        out=worker.execute_tool("python",{"code":f"robo.travel_to(source_sample_id={sid!r}, height_above_source_m=.18)"}) if python_call else worker.execute_tool("travel_to",{"source_sample_id":sid,"height_above_source_m": .18})
        assert not out.result.get("error") and not out.result.get("exception")
        worker.execute_tool("finish",{"status":"success","summary":"Bounded coarse route returned; planner judges identity before contact."})
        return {"status":"completed"}
    monkeypatch.setattr(LiberoRobot,"segment",segment)
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",3,10,scoped=True),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    out=top.execute_tool("coder_4b",{"mode":"travel","grip":"open","subgoal":"Identify the requested cup and approach safely."})
    assert out.result["travel"]["reached"] and out.result["overlapping_descriptions"]
    assert out.result["travel"]["source_sample_id"] == "s1"
    assert all(r.tool == "move_to" and r.kwargs["gripper"] == -1 for r in robo._ledger.records if r.stateful)


def test_guide_queries_preserve_prior_actual_citations(tmp_path):
    from pyrualean.evidence import EvidenceBook
    (tmp_path/"a.md").write_text("# First rule\nalphaexclusive keep its condition.\n")
    (tmp_path/"b.md").write_text("# Second rule\nbetaexclusive keep the other condition.\n")
    book=EvidenceBook(tmp_path)
    first=book.search("alphaexclusive")
    second=book.search("betaexclusive")
    assert {x["source"] for x in book.excerpts} == {"a.md", "b.md"}
    assert second == [x for x in book.excerpts if x["source"]=="b.md"]
    book.search("alphaexclusive")
    assert len(book.excerpts)==2 and book.excerpts[-1]==first[0]


def test_guide_citation_history_is_bounded(tmp_path):
    from pyrualean.evidence import EvidenceBook
    for index in range(12):
        (tmp_path/f"{index}.md").write_text(f"# Conditional rule\nunique_topic_{index} applies only here.\n")
    book=EvidenceBook(tmp_path)
    for index in range(12):book.search(f"unique_topic_{index}")
    assert len(book.excerpts)==8
    assert {x["source"] for x in book.excerpts} == {f"{index}.md" for index in range(4,12)}



def test_scoped_read_only_properties_remain_compatible_and_done_is_live(robo, tmp_path, monkeypatch):
    from pyrualean.coder import _ScopedRobotView
    from types import SimpleNamespace
    source=SimpleNamespace(done=False);view=_ScopedRobotView(_robot=source)
    assert not view.done
    source.done=True
    assert view.done
    with pytest.raises(AttributeError):view.done=False
    def run(prompt, images, worker, **kwargs):
        out=worker.execute_tool("python",{"code":"assert robo.OPEN == -1.0; assert robo.CLOSE == 1.0; assert robo.CAMERAS == ('agentview','wrist'); assert not robo.done"})
        assert not out.result.get("exception")
        blocked=worker.execute_tool("python",{"code":"robo.set_gripper(robo.CLOSE)"})
        assert "AttributeError" in blocked.result["exception"]
        worker.execute_tool("finish",{"status":"success","summary":"Read-only properties available; contact remains blocked."})
        return {"status":"completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    top.execute_tool("coder_4b",{"mode":"observe","subgoal":"Inspect the current robot state."})
    assert not [r for r in robo._ledger.records if r.stateful]


@pytest.mark.parametrize("scoped", [False,True])
def test_optional_unknown_endpoint_matches_schema_and_handler(robo,tmp_path,scoped):
    from jsonschema import ValidationError, validate
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=scoped),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    request={"subgoal":"Locate requested object."}
    if scoped:request.update(mode="travel",grip="open")
    else:request["target_xyz"]=None
    schema=next(t["input_schema"] for t in top.get_tools_spec() if t["name"] == "coder_4b")
    validate(request,schema)
    fields=top._subgoal_args(request)
    assert isinstance(fields,dict) and "target_xyz" not in fields
    for malformed in ([.1,.2],[.1,.2,"unknown"],"unknown"):
        with pytest.raises(ValidationError):validate({**request,"target_xyz":malformed},schema)
    if scoped:
        with pytest.raises(ValidationError):validate({**request,"target_xyz":[.1,.2,.3]},schema)


def test_scoped_narrative_is_fallible_and_actual_computation_stays_separate(robo, tmp_path, monkeypatch):
    encode = json.dumps

    def post(client, url, *, json, timeout):
        return httpx.Response(200, json={"choices": [{"message": {"tool_calls": [{
            "id": "computed", "type": "function", "function": {
                "name": "python", "arguments": encode({"code": 'print("frame=0 visible median=0.42"); finish("success", "median=9.9")'}),
            },
        }]}}]})

    monkeypatch.setattr(httpx.Client, "post", post)
    top = CoderPlannerToolkit(
        robo, coder=CoderConfig("http://localhost:18629/v1", 2, 10, scoped=True),
        out_dir=tmp_path, arm="cells", workspace=tmp_path / "planner",
    )
    top.policy_deadline = time.perf_counter() + 20
    response = top.execute_tool("coder_4b", {"mode": "observe", "subgoal": "Measure visible evidence."})
    assert response.result["status"] == "observation_returned"
    assert response.result["python_outputs"] == ["frame=0 visible median=0.42"]
    assert response.result["worker_notes"] == "median=9.9"
    assert "numeric_evidence" not in response.result
    assert "partial_outputs" not in response.result
    assert top.finish is None and not robo._ledger.stateful_calls()


def test_filtered_samples_share_source_frame_without_overwriting_each_other(robo, tmp_path, monkeypatch):
    import numpy as np
    from pyrualean.libero import LiberoRobot, Segment
    from jsonschema import validate
    monkeypatch.setattr(LiberoRobot, "segment", lambda self, prompt, *, point, camera, step, min_score:
                        Segment(True, (1, 2, 1), .8, [0, 0, 2, 2], camera, step, None, None))
    monkeypatch.setattr(LiberoRobot, "world_map", lambda *a, **kw: np.array([[[1, 1, 1], [2, 1, 2]], [[1, 2, 1], [2, 2, 2]]]))
    def run(prompt, images, worker, **kwargs):
        measured = worker.execute_tool("measure_objects", {"targets": [{"description": "visible candidate"}]})
        sid = measured.result["scene_evidence"][0]["current"]["sample_id"]
        request = {"regions": [{"sample_id": sid, "filters": {"z_range": [.9, 1.1]}, "fit_plane": True},
                               {"sample_id": sid, "filters": {"z_range": [1.9, 2.1]}}]}
        schema = next(t["input_schema"] for t in worker.get_tools_spec() if t["name"] == "measure_regions")
        validate(request, schema)
        reply = worker.execute_tool("measure_regions", request)
        assert not reply.result["unresolved"]
        low, high = reply.result["numeric_evidence"]
        assert low["sample_id"] != high["sample_id"] and low["source_sample_id"] == high["source_sample_id"] == sid
        assert low["camera"] == high["camera"] == "agentview" and low["step"] == high["step"] == 0
        assert low["valid_pixels"] == high["valid_pixels"] == 2
        assert low["axis_min_max_xyz_m"][1][2] == 1 and high["axis_min_max_xyz_m"][0][2] == 2
        bad = worker.execute_tool("measure_regions", {"regions": [{"sample_id": sid, "frame": "before", "filters": {"z_range": [.9, 1.1]}}]})
        assert bad.result["unresolved"]
        worker.execute_tool("finish", {"status": "success", "summary": "Selected pixels measured; semantics unverified."})
        return {"status": "completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 2, 10, scoped=True),
                              out_dir=tmp_path, arm="cells", workspace=tmp_path / "planner")
    top.policy_deadline = time.perf_counter() + 20
    top.execute_tool("coder_4b", {"mode": "observe", "subgoal": "Compare visible subregions."})
    assert not robo._ledger.stateful_calls()


def test_scoped_exhausted_python_budget_yields_without_another_model_round(robo, backend, tmp_path, monkeypatch):
    def run(prompt, images, worker, **kwargs):
        worker.execute_tool("python", {"code": "print('frame0 useful=0.42')"})
        blocked = worker.execute_tool("python", {"code": "print('must not execute')"})
        assert "Coder cell budget" in blocked.result["error"]
        assert worker.finish is not None
        return {"status": "completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 1, 10, scoped=True),
                              out_dir=tmp_path, arm="cells", workspace=tmp_path / "planner", max_turns=2)
    top.policy_deadline = time.perf_counter() + 20
    response = top.execute_tool("coder_4b", {"mode": "observe", "subgoal": "Return evidence, then yield."})
    assert response.result["status"] == "subgoal_cell_limit"
    assert response.result["partial_outputs"] == ["frame0 useful=0.42"]
    assert top.finish is None and not backend.cancelled
    assert top.execute_tool("python", {"code": "42"}).result["value"] == "42"


@pytest.mark.parametrize("failure", [False, True])
def test_same_frame_handoff_is_bounded_and_resets_after_action(robo,backend,tmp_path,monkeypatch,failure):
    seen=[]
    def run(prompt,images,worker,**kwargs):
        seen.append(prompt)
        if failure:raise RuntimeError("worker unavailable")
        worker.execute_tool("finish",{"status":"success","summary":"Untrusted scene claim."})
        return {"status":"completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner",max_turns=10)
    top.policy_deadline=time.perf_counter()+20
    for i in range(2):
        out=top.execute_tool("coder_4b",{"mode":"observe","subgoal":"Observe the scene."})
        assert out.result["same_frame_attempts_left"] == 1-i
    stopped=top.execute_tool("coder_4b",{"mode":"travel","grip":"open","subgoal":"Try the same scene again."})
    assert stopped.result["status"] == "escalation_required"
    assert stopped.result["observed_state"]["step"] == 0
    assert len(seen) == 2
    assert top.delegations[-1]["host_only"] is True
    assert not [r for r in robo._ledger.records if r.stateful]
    # A direct read does not reset uncertainty; a real action creates a new frame.
    top.execute_tool("python",{"code":"robo.state()"})
    assert top.execute_tool("coder_4b",{"mode":"observe","subgoal":"Same unchanged scene."}).result["status"] == "escalation_required"
    assert len(seen) == 2
    top.execute_tool("python",{"code":"robo.move_to([0.02,0,0.68])"})
    assert top.execute_tool("coder_4b",{"mode":"observe","subgoal":"Observe changed scene."}).result["same_frame_attempt"] == 1
    assert len(seen) == 3


def test_embedded_observation_uses_the_same_frame_allowance(robo,tmp_path,monkeypatch):
    seen=[]
    def run(prompt,images,worker,**kwargs):
        seen.append(prompt);worker.execute_tool("finish",{"status":"success","summary":"Observation."});return {"status":"completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner",max_turns=8)
    top.policy_deadline=time.perf_counter()+20
    for i in range(3):
        result=top.execute_tool("python",{"code":"robo.state()","observe_after":"Observe unchanged scene."})
    assert len(seen) == 2
    assert result.result["observation"]["status"] == "escalation_required"
    assert top._cell_index == 3 and top._standalone_delegations == 0


def test_scoped_worker_route_schema_requires_measured_anchor(robo,tmp_path,monkeypatch):
    from jsonschema import ValidationError, validate
    def run(prompt,images,worker,**kwargs):
        schema=next(t["input_schema"] for t in worker.get_tools_spec() if t["name"] == "travel_to")
        with pytest.raises(ValidationError):validate({"xyz":[.1,0,.7]},schema)
        sid=_measured_anchor(worker,[.1,0,.52])
        args={"source_sample_id":sid,"height_above_source_m": .18};validate(args,schema)
        worker.execute_tool("travel_to",args);worker.execute_tool("finish",{"status":"success","summary":"Route."})
        return {"status":"completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    assert top.execute_tool("coder_4b",{"mode":"travel","grip":"open","subgoal":"Measure and approach."}).result["travel"]["reached"]


@pytest.mark.parametrize("bad", [False,True])
def test_numeric_mask_excludes_background_or_reports_bad_alignment(robo,backend,tmp_path,monkeypatch,bad):
    import io
    import numpy as np
    from pyrualean.libero import LiberoRobot, Segment
    def segment(self,prompt,*,point,camera,step,min_score):
        return Segment(True,(.1,.2,.5),.8,[0,0,4,4],camera,step,None,None,"segment_mask_00.npz")
    original=backend.artifact
    def artifact(name,step=-1):
        if name=="segment_mask_00.npz":
            mask=np.zeros((2,2) if bad else (1024,1024),bool);mask[0,0]=True
            b=io.BytesIO();np.savez(b,array=mask);return b.getvalue()
        if name=="agentview_world_high.npz":
            world=np.ones((1024,1024,3),np.float32)*9;world[0,0]=[.1,.2,.5]
            b=io.BytesIO();np.savez(b,array=world);return b.getvalue()
        return original(name,step)
    monkeypatch.setattr(LiberoRobot,"segment",segment);monkeypatch.setattr(backend,"artifact",artifact)
    def run(prompt,images,worker,**kwargs):
        m=worker.execute_tool("measure_objects",{"targets":[{"description":"object"}]})
        sid=m.result["scene_evidence"][0]["current"]["sample_id"]
        n=worker.execute_tool("measure_regions",{"regions":[{"sample_id":sid}]})
        if bad:
            assert n.result["unresolved"] and not n.result["numeric_evidence"]
        else:
            v=n.result["numeric_evidence"][0]
            assert v["valid_pixels"]==1 and v["axis_min_max_xyz_m"]==[[.1,.2,.5],[.1,.2,.5]]
            assert v["selection_kind"]=="segmentation_mask"
        worker.execute_tool("finish",{"status":"success","summary":"Read-only result."});return {"status":"completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    top.execute_tool("coder_4b",{"mode":"observe","subgoal":"Measure selected visible object."})
    assert not [r for r in robo._ledger.records if r.stateful]


def test_grounded_report_resolves_actual_values_and_rejects_invalid_refs(robo, tmp_path, monkeypatch):
    def run(prompt, images, worker, **kwargs):
        worker.numeric_evidence["g_current"] = {
            "sample_id": "g_current", "camera": "wrist", "step": 0,
            "pixel_rows": [10, 20], "pixel_cols": [30, 40], "valid_pixels": 12,
            "min_z_sample": {"pixel_rc": [15, 33], "xyz_m": [.1, .2, .3]},
            "axis_quantiles_xyz_m": {"p50": [.4, .5, .6]}}
        worker._previewed_samples.add("g_current")
        for bad in ("not-a-list", [None], ["g_current"] * 7):
            with pytest.raises(ValueError):
                worker._compile_report({"samples": bad})
        rejected = worker._compile_report({"samples": ["missing"]})
        assert rejected["unresolved_samples"] and not rejected["numeric_evidence"] and worker.finish is None
        worker.execute_tool("finish", {"status": "success", "summary": "Visible candidate; hidden base uncertain.",
            "samples": ["g_current"], "unknowns": ["Occluded base cannot be measured."]})
        assert worker.finish is not None
        return {"status": "completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 2, 10, scoped=True),
        out_dir=tmp_path, arm="cells", workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    response=top.execute_tool("coder_4b", {"mode":"observe", "subgoal":"Read visible selected geometry."})
    report=response.result["grounded_report"]
    value=response.result["numeric_evidence"][0]
    assert value["min_z_sample"] == {"pixel_rc":[15,33], "xyz_m":[.1,.2,.3]}
    assert value["camera"] == "wrist"
    assert report["unknowns"] == ["Occluded base cannot be measured."]
    assert "front_edge" not in value and "contact_point" not in value
    raw=json.loads((tmp_path/"delegations/001/numeric_evidence.json").read_text())
    assert raw[0]["axis_quantiles_xyz_m"]["p50"] == [.4,.5,.6]
    assert not robo._ledger.stateful_calls() and top.finish is None


def test_finish_segment_reference_computes_default_statistics_without_worker_recopier(robo, tmp_path, monkeypatch):
    import numpy as np
    from pyrualean.libero import LiberoRobot
    calls=[]
    def world(*args, **kwargs):
        calls.append(kwargs)
        data=np.zeros((1024,1024,3));data[:]=[.1,.2,.4];data[20,10]=[.8,.9,.3]
        return data
    monkeypatch.setattr(LiberoRobot,"world_map",world)
    def run(prompt,images,worker,**kwargs):
        sid=_measured_anchor(worker,[.1,.2,.4])
        worker._previews_left=0
        result=worker.execute_tool("finish",{"status":"success","summary":"Selected visible surface; identity still fallible.",
            "samples":[sid]})
        assert result.result["ok"]
        return {"status":"completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    result=top.execute_tool("coder_4b",{"mode":"observe","subgoal":"Get visible bounds and lowest selected pixel."})
    value=result.result["numeric_evidence"][0]
    assert value["min_z_sample"]=={"pixel_rc":[20,10],"xyz_m":[.8,.9,.3]}
    assert value["axis_min_max_xyz_m"]==[[.1,.2,.3],[.8,.9,.4]]
    assert value["source_sample_id"].startswith("s") and value["sample_id"].startswith("g")
    assert len(calls)==1 and not robo._ledger.stateful_calls()


def test_worker_decoder_option_is_recorded_and_passed(robo,tmp_path,monkeypatch):
    import argparse
    from pyrualean.coder import add_coder_args,coder_config
    parser=argparse.ArgumentParser();add_coder_args(parser)
    args=parser.parse_args(["--coder-base-url","http://localhost:18629/v1","--coder-no-thinking"])
    config=coder_config(parser,args)
    assert config.thinking is False
    with pytest.raises(SystemExit):coder_config(parser,parser.parse_args(["--coder-no-thinking"]))
    seen=[]
    def run(prompt,images,worker,**kwargs):
        seen.append(kwargs["extra_body"]["chat_template_kwargs"])
        worker.execute_tool("finish",{"status":"success","summary":"Read only."})
        return {"status":"completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=config,out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    top.execute_tool("coder_4b",{"subgoal":"Read current evidence."})
    assert seen==[{"enable_thinking":False}]


def test_independent_before_point_is_frame_pinned_without_current_pixel_reuse(robo,tmp_path,monkeypatch):
    from pyrualean.libero import LiberoRobot,Segment
    from jsonschema import validate
    calls=[]
    def segment(self,prompt,*,point,camera,step,min_score):
        calls.append((point,step));return Segment(True,(.1,.2,.9),.8,[40,30,80,70],camera,step,None,None)
    def run(prompt,images,worker,**kwargs):
        schema=next(x["input_schema"] for x in worker.get_tools_spec() if x["name"]=="measure_objects")
        args={"targets":[{"point":[45,60],"frame":"current"},{"point":[55,65],"frame":"before"}]}
        validate(args,schema);out=worker.execute_tool("measure_objects",args)
        assert not out.result["unresolved"]
        assert len(out.result["scene_evidence"])==2
        worker.execute_tool("finish",{"status":"success","summary":"Independent frame selections; correspondence unverified."})
        return {"status":"completed"}
    monkeypatch.setattr(LiberoRobot,"segment",segment);monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    top.execute_tool("python",{"code":"robo.pi0_pick('object')","observe_after":"Compare the same object."})
    assert calls==[([45,60],1),([55,65],0)]
    assert [r.tool for r in robo._ledger.records if r.stateful]==["pi0_pick"]


def test_partial_report_yields_good_fields_and_unknowns_in_one_finish(robo,tmp_path,monkeypatch):
    def run(prompt,images,worker,**kwargs):
        worker.numeric_evidence["g_current"]={"sample_id":"g_current","camera":"agentview","step":0,"axis_quantiles_xyz_m":{"p50":[.1,.2,.3]}}
        worker._previews_left=0
        result=worker.execute_tool("finish",{"status":"success","summary":"Visible surface available; hidden base uncertain.",
            "samples":["g_current", "missing"]})
        assert result.result["ok"] and worker.finish is not None
        return {"status":"completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    result=top.execute_tool("coder_4b",{"mode":"observe","subgoal":"Get visible evidence, return missing parts as unknown."})
    report=result.result["grounded_report"]
    assert len(result.result["numeric_evidence"])==len(report["unresolved_samples"])==1
    assert result.result["numeric_evidence"][0]["axis_quantiles_xyz_m"]["p50"]==[.1,.2,.3]
    assert report["unresolved_samples"][0]["sample_id"]=="missing"
    assert not robo._ledger.stateful_calls() and top.finish is None


def test_repeated_nested_measurement_errors_stop_worker_only(robo,tmp_path,monkeypatch):
    def run(prompt,images,worker,**kwargs):
        for _ in range(2):
            result=worker.execute_tool("measure_regions",{"regions":[{"sample_id":"missing"}]})
            assert result.result["unresolved"]
        assert worker.finish["status"]=="stuck"
        return {"status":"completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    result=top.execute_tool("coder_4b",{"mode":"observe","subgoal":"Read requested surface."})
    assert result.result["status"]=="reported_stuck" and top.finish is None
    assert not robo._ledger.stateful_calls()


def test_return_omits_unselected_candidates_but_preserves_audit_log(robo,tmp_path,monkeypatch):
    import numpy as np
    from pyrualean.libero import LiberoRobot,Segment
    monkeypatch.setattr(LiberoRobot,"segment",lambda self,prompt,**kw: Segment(True,(.1,.2,.3),.8,[1,1,3,3],kw["camera"],kw["step"],None,None))
    monkeypatch.setattr(LiberoRobot,"world_map",lambda *a,**kw: np.tile([.1,.2,.3],(1024,1024,1)))
    def run(prompt,images,worker,**kwargs):
        measured=worker.execute_tool("measure_objects",{"targets":[{"description":"target"},{"description":"rejected candidate"}]})
        sid=measured.result["scene_evidence"][0]["current"]["sample_id"];worker._previews_left=0
        worker.execute_tool("finish",{"status":"success","summary":"Selected visible candidate; other candidate not endorsed.",
            "samples":[sid]})
        return {"status":"completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    out=top.execute_tool("coder_4b",{"mode":"observe","subgoal":"Choose the requested candidate and return its visible reading."})
    assert [r["query"] for r in out.result["scene_evidence"]]==["target"]
    saved=json.loads((tmp_path/"delegations/001/scene_evidence.json").read_text())
    assert [r["query"] for r in saved]==["target","rejected candidate"]


def test_combined_guide_query_returns_original_citations_even_without_worker_search(robo,tmp_path,monkeypatch):
    from jsonschema import validate
    workspace=tmp_path/"planner";guides=workspace/"guides";guides.mkdir(parents=True)
    original="# Coarse motion rule\nStop when a waypoint is not reached; return the actual pose.\n"
    (guides/"rules.md").write_text(original)
    def run(prompt,images,worker,**kwargs):
        assert "initial cited passages" in prompt and "Stop when a waypoint" in prompt
        worker.execute_tool("finish",{"status":"success","summary":"Rules retrieved; visible identity unknown.","samples":[],"unknowns":["No reliable target selected."]})
        return {"status":"completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True),out_dir=tmp_path,arm="cells",workspace=workspace)
    top.policy_deadline=time.perf_counter()+20
    request={"mode":"observe","subgoal":"Inspect the current target.","guide_query":"coarse motion waypoint reached"}
    schema=next(x["input_schema"] for x in top.get_tools_spec() if x["name"]=="coder_4b")
    validate(request,schema);result=top.execute_tool("coder_4b",request)
    assert result.result["guide_excerpts"][0]["source"]=="rules.md"
    assert "Stop when a waypoint" in result.result["guide_excerpts"][0]["text"]
    assert "No reliable target" in result.result["grounded_report"]["unknowns"][0]
    assert not robo._ledger.stateful_calls()


def test_appearance_evidence_is_cached_and_remains_fallible(robo,tmp_path,monkeypatch):
    from pyrualean.libero import LiberoRobot,Segment
    seen=[]
    monkeypatch.setattr(LiberoRobot,"segment",lambda self,prompt,**kw: Segment(True,(.1,.2,.3),.8,[1,1,3,3],kw["camera"],kw["step"],None,None,"segment_mask_00.npz"))
    def describe(robot,camera,frame,**kwargs):
        seen.append((camera,frame["step"],frame["sample_id"]))
        assert "subgoal" not in kwargs and "query" not in kwargs
        return {"status":"described","visible_content":"A bottle labelled BBQ.","meaning":"Fallible selected-pixel evidence."}
    monkeypatch.setattr("pyrualean.appearance.describe_sample",describe)
    def run(prompt,images,worker,**kwargs):
        assert "separate blind description" in prompt
        for _ in range(2):
            measured=worker.execute_tool("measure_objects",{"targets":[{"description":"expected ketchup"}]})
            assert measured.result["scene_evidence"][0]["current"]["appearance_evidence"]["visible_content"]=="A bottle labelled BBQ."
        worker.execute_tool("finish",{"status":"success","summary":"Selected appearance conflicts with the request; identity unresolved."})
        return {"status":"completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True,appearance_evidence=True),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    result=top.execute_tool("coder_4b",{"mode":"observe","subgoal":"Find ketchup, return unknown if mismatched."})
    assert len(seen)==1
    assert result.result["scene_evidence"][0]["current"]["appearance_evidence"]["visible_content"]=="A bottle labelled BBQ."
    assert not robo._ledger.stateful_calls() and top.finish is None


@pytest.mark.parametrize("measured_step,current_count,other_steps",[(0,0,[0]),(1,1,[])])
def test_numeric_coverage_cannot_make_before_measurement_look_current(robo,tmp_path,monkeypatch,measured_step,current_count,other_steps):
    def run(prompt,images,worker,**kwargs):
        worker.numeric_evidence["g_selected"]={"sample_id":"g_selected","camera":"agentview","step":measured_step,
            "axis_quantiles_xyz_m":{"p50":[.1,.2,.3]}}
        worker._previews_left=0
        worker.execute_tool("finish",{"status":"success","summary":"Visible evidence; current identity remains a heuristic.","samples":["g_selected"]})
        return {"status":"completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    result=top.execute_tool("python",{"code":"robo.pi0_pick('object')","observe_after":"Observe after this contact."})
    observation=result.result["observation"]
    assert observation["numeric_coverage"]=={"scene_step":1,"samples_at_scene_step":current_count,"other_sample_steps":other_steps}
    assert observation["numeric_evidence"][0]["step"]==measured_step
    assert [r.tool for r in robo._ledger.records if r.stateful]==["pi0_pick"]


def test_extra_metrology_does_not_evict_a_requested_earlier_result(robo,tmp_path,monkeypatch):
    import numpy as np
    from pyrualean.libero import LiberoRobot
    monkeypatch.setattr(LiberoRobot,"world_map",lambda *a,**kw:np.tile([.1,.2,.9],(1024,1024,1)))
    def run(prompt,images,worker,**kwargs):
        worker._previews_left=0;first=None
        for index in range(8):
            result=worker.execute_tool("measure_regions",{"regions":[{"label":"visible region","rows":[0,2],"cols":[0,2],"filters":{"z_range":[.5,1+index/8]}}]})
            assert not result.result["unresolved"]
            assert len(result.result["numeric_evidence"])<=6
            if first is None:first=result.result["numeric_evidence"][0]["sample_id"]
        assert first not in [x["sample_id"]for x in result.result["numeric_evidence"]]
        assert first in worker.numeric_evidence
        last=result.result["numeric_evidence"][-1]["sample_id"]
        worker.execute_tool("finish",{"status":"success","summary":"Earlier and later measurements remain available.","samples":[first,last]})
        return {"status":"completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",2,10,scoped=True),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner")
    top.policy_deadline=time.perf_counter()+20
    result=top.execute_tool("coder_4b",{"mode":"observe","subgoal":"Measure several visible features and retain selected earlier results."})
    assert len(result.result["numeric_evidence"])==2 and not result.result["grounded_report"]["unresolved_samples"]
    assert result.result["numeric_evidence"][0]["selection"]["z_range"]==[.5,1.0]
    assert result.result["numeric_evidence"][1]["selection"]["z_range"]==[.5,1.875]
    assert len(json.loads((tmp_path/"delegations/001/numeric_evidence.json").read_text()))==8
    assert not robo._ledger.stateful_calls() and top.finish is None


@pytest.mark.parametrize("anchor_z", [.06, .93])
def test_travel_absolute_height_error_is_action_free_and_default_can_recover(robo, tmp_path, monkeypatch, anchor_z):
    def run(prompt, images, worker, **kwargs):
        # Same contract works for scenes with different world origins.
        sid = _measured_anchor(worker, [.1, 0, anchor_z])
        before = [r for r in robo._ledger.records if r.stateful]
        rejected = worker.execute_tool("travel_to", {
            "source_sample_id": sid, "height_above_source_m": .18, "travel_z": .15})
        assert "absolute world z" in rejected.result["error"]
        assert "start_z=" in rejected.result["error"] and "hover_z=" in rejected.result["error"]
        assert "Omit travel_z" in rejected.result["error"]
        assert [r for r in robo._ledger.records if r.stateful] == before
        result = worker.execute_tool("travel_to", {"source_sample_id": sid, "height_above_source_m": .18})
        assert result.result["travel"]["target_xyz"] == pytest.approx([.1, 0, anchor_z + .18])
        worker.execute_tool("finish", {"status": "success", "summary": "Return actual route result."})
        return {"status": "completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 6, 10, scoped=True),
                              out_dir=tmp_path, arm="cells", workspace=tmp_path / "planner")
    top.policy_deadline = time.perf_counter() + 20
    out = top.execute_tool("coder_4b", {"mode": "travel", "grip": "open", "subgoal": "Approach the measured object; stop .18m above it."})
    assert out.result["travel"]["target_xyz"] == pytest.approx([.1, 0, anchor_z + .18])
    assert all(r.tool == "move_to" and r.kwargs["gripper"] == -1.0 for r in robo._ledger.records if r.stateful)
    assert not list((tmp_path / "delegations").glob("*/workspace/cell_*.py"))


def test_travel_report_resolves_saved_surface_after_motion_without_more_robot_actions(robo, tmp_path, monkeypatch):
    import numpy as np
    from pyrualean.libero import LiberoRobot
    monkeypatch.setattr(LiberoRobot, "world_map", lambda *a, **kw: np.tile([.1, 0, .6], (1024, 1024, 1)))
    saved = {}
    def run(prompt, images, worker, **kwargs):
        sid = _measured_anchor(worker, [.1, 0, .6])
        worker.execute_tool("travel_to", {"source_sample_id": sid, "height_above_source_m": .18})
        saved["stateful"] = robo._ledger.stateful_calls()
        worker._previews_left = 0
        reply = worker.execute_tool("finish", {"status": "success", "summary": "Original measured source; actual route is separate.", "samples": [sid]})
        assert not reply.result.get("error")
        assert robo._ledger.stateful_calls() == saved["stateful"]
        return {"status": "completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 6, 10, scoped=True),
                              out_dir=tmp_path, arm="cells", workspace=tmp_path / "planner")
    top.policy_deadline = time.perf_counter() + 20
    out = top.execute_tool("coder_4b", {"mode": "travel", "grip": "open", "subgoal": "Measure source and hover .18m above it."})
    assert "numeric_evidence" in out.result, out.result
    assert len(out.result["numeric_evidence"]) == 1
    assert not out.result["grounded_report"]["unresolved_samples"]
    measurement = out.result["numeric_evidence"][0]
    assert measurement["step"] == 0 and measurement["axis_quantiles_xyz_m"]["p50"] == [.1, 0, .6]
    final_step = out.result["observed_state"]["step"]
    assert final_step > 0
    assert out.result["numeric_coverage"] == {"scene_step": final_step, "samples_at_scene_step": 0, "other_sample_steps": [0]}
    assert robo._ledger.stateful_calls() == saved["stateful"]


def test_missing_travel_gets_one_action_or_unknown_reminder_then_returns_partial_evidence(robo, tmp_path, monkeypatch):
    def run(prompt, images, worker, **kwargs):
        worker._previews_left = 0
        worker.numeric_evidence["receiver"] = {"sample_id": "receiver", "camera": "agentview", "step": 0,
            "axis_quantiles_xyz_m": {"p50": [.1, .2, .3]}}
        report = {"status": "success", "summary": "Claimed final hover, but no route was executed.", "samples": ["receiver"]}
        first = worker.execute_tool("finish", report)
        assert "No coarse route executed" in first.result["review_required"] and worker.finish is None
        # A second unsupported claim ends the worker; there is no unbounded reminder loop.
        second = worker.execute_tool("finish", report)
        assert not second.result.get("review_required") and worker.finish is not None
        return {"status": "completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 6, 10, scoped=True),
                              out_dir=tmp_path, arm="cells", workspace=tmp_path / "planner")
    top.policy_deadline = time.perf_counter() + 20
    out = top.execute_tool("coder_4b", {"mode": "travel", "grip": "hold", "subgoal": "Carry the held object to a hover above receiver."})
    assert out.result["route_status"] == "not_executed" and out.result["status"] == "observation_returned"
    assert out.result["numeric_evidence"][0]["sample_id"] == "receiver"
    assert not robo._ledger.stateful_calls() and top.finish is None


@pytest.mark.parametrize("can_travel", [True, False])
def test_missing_travel_reminder_allows_a_real_route_or_an_uncertain_return(robo, tmp_path, monkeypatch, can_travel):
    def run(prompt, images, worker, **kwargs):
        worker._previews_left = 0
        first = worker.execute_tool("finish", {"status": "success", "summary": "Measured destination."})
        assert "review_required" in first.result
        if can_travel:
            sid = _measured_anchor(worker, [.1, 0, .6])
            worker.execute_tool("travel_to", {"source_sample_id": sid, "height_above_source_m": .18})
        worker._previews_left = 0
        worker.execute_tool("finish", {"status": "success" if can_travel else "stuck",
            "summary": "Return measured route outcome." if can_travel else "Receiver is occluded; route remains uncertain."})
        return {"status": "completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 6, 10, scoped=True),
                              out_dir=tmp_path, arm="cells", workspace=tmp_path / "planner")
    top.policy_deadline = time.perf_counter() + 20
    out = top.execute_tool("coder_4b", {"mode": "travel", "grip": "hold", "subgoal": "Carry to receiver hover if route is clear, otherwise return unknown."})
    if can_travel:
        assert out.result["route_status"] == "reached" and out.result["travel"]["reached"]
        assert all(r.tool == "move_to" and r.kwargs["gripper"] == 1 for r in robo._ledger.records if r.stateful)
    else:
        assert out.result["route_status"] == "not_executed" and out.result["status"] == "reported_stuck"
        assert not robo._ledger.stateful_calls() and top.finish is None


def test_repeated_identical_regions_are_one_read_but_distinct_region_limit_remains(robo, tmp_path, monkeypatch):
    import numpy as np
    from pyrualean.libero import LiberoRobot
    monkeypatch.setattr(LiberoRobot, "world_map", lambda *a, **kw: np.tile([.1, .2, .9], (1024, 1024, 1)))
    def run(prompt, images, worker, **kwargs):
        worker._previews_left = 0
        first = {"rows": [0, 2], "cols": [0, 2], "filters": {"z_range": [.8, 1.]}}
        other = {"rows": [2, 4], "cols": [2, 4], "filters": {"z_range": [.8, 1.]}}
        result = worker.execute_tool("measure_regions", {"regions": [first] + [other] * 7})
        assert not result.result["unresolved"] and len(result.result["numeric_evidence"]) == 2
        assert all(x["valid_pixels"] == 4 for x in result.result["numeric_evidence"])
        assert all(x["axis_quantiles_xyz_m"]["p50"] == [.1, .2, .9] for x in result.result["numeric_evidence"])
        too_many = worker.execute_tool("measure_regions", {"regions": [dict(first, label=str(i)) for i in range(7)]})
        assert "six distinct regions" in too_many.result["error"]
        worker.execute_tool("finish", {"status": "success", "summary": "Two actual numerical regions, duplicate reads omitted."})
        return {"status": "completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 6, 10, scoped=True),
                              out_dir=tmp_path, arm="cells", workspace=tmp_path / "planner")
    top.policy_deadline = time.perf_counter() + 20
    out = top.execute_tool("coder_4b", {"mode": "observe", "subgoal": "Return two different visible measurement regions."})
    assert len(out.result["numeric_evidence"]) == 2 and not robo._ledger.stateful_calls()


@pytest.mark.parametrize("requested", [False, True])
def test_canonical_stats_available_before_worker_finish_and_images_are_opt_in(robo, tmp_path, monkeypatch, requested):
    import numpy as np
    from pyrualean.libero import LiberoRobot, Segment
    monkeypatch.setattr(LiberoRobot, "segment", lambda self, prompt, **kw: Segment(True, (.1, .2, .9), .8, [1, 1, 3, 3], kw["camera"], kw["step"], None, None))
    monkeypatch.setattr(LiberoRobot, "world_map", lambda *a, **kw: np.tile([.1, .2, .9], (1024, 1024, 1)))
    def run(prompt, images, worker, **kwargs):
        measured = worker.execute_tool("measure_objects", {"targets": [{"description": "visible object"}]})
        assert measured.result["numeric_evidence"][0]["valid_pixels"] == 4
        assert measured.result["selected_pixel_previews"] and measured.images
        sid = measured.result["scene_evidence"][0]["current"]["sample_id"]
        worker._previews_left = 0
        worker.execute_tool("finish", {"status": "success", "summary": "Selected pixels remain unverified object geometry.", "samples": [sid]})
        return {"status": "completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 6, 10, scoped=True), out_dir=tmp_path, arm="cells", workspace=tmp_path / "planner")
    top.policy_deadline = time.perf_counter() + 20
    result = top.execute_tool("coder_4b", {"mode": "observe", "subgoal": "Read this visible surface.", "evidence_images": requested})
    assert len(result.images) == int(requested)
    assert result.result["numeric_evidence"][0]["valid_pixels"] == 4
    assert ("evidence_preview" in result.result) == requested
    assert not robo._ledger.stateful_calls() and top.finish is None


def test_embedded_evidence_preview_preserves_old_frame_and_only_parent_contact(robo, tmp_path, monkeypatch):
    import numpy as np
    from pyrualean.libero import LiberoRobot
    def run(prompt, images, worker, **kwargs):
        worker.numeric_evidence["prior"] = {"sample_id": "prior", "camera": "agentview", "step": 0,
            "pixel_rows": [1, 3], "pixel_cols": [1, 3], "valid_pixels": 4}
        worker._previews_left = 0
        worker.execute_tool("finish", {"status": "success", "summary": "Old frame is not a current moved-object pose.", "samples": ["prior"]})
        return {"status": "completed"}
    seen = []
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    monkeypatch.setattr(LiberoRobot, "world_map", lambda *a, **kw: np.tile([.1, .2, .9], (1024, 1024, 1)))
    def rgb(self, camera="agentview", **kwargs):
        seen.append(kwargs["step"]); return np.zeros((1024, 1024, 3), np.uint8)
    monkeypatch.setattr(LiberoRobot, "image", rgb)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 6, 10, scoped=True), out_dir=tmp_path, arm="cells", workspace=tmp_path / "planner", images="on-demand")
    top.policy_deadline = time.perf_counter() + 20
    result = top.execute_tool("python", {"code": "robo.pi0_pick('object')", "observe_after": "Give source-tagged surface evidence.", "evidence_images": True})
    assert len(result.images) == 1 and seen == [0]
    assert result.result["observation"]["numeric_coverage"] == {"scene_step": 1, "samples_at_scene_step": 0, "other_sample_steps": [0]}
    assert [r.tool for r in robo._ledger.records if r.stateful] == ["pi0_pick"]


def test_travel_refreshes_camera_and_depth_frames_for_readonly_post_observation(robo, tmp_path, monkeypatch):
    import numpy as np
    from pyrualean.libero import LiberoRobot
    monkeypatch.setattr(LiberoRobot, "world_map", lambda *a, **kw: np.tile([.1, 0, .6 + .01 * kw["step"]], (1024, 1024, 1)))
    def run(prompt, images, worker, **kwargs):
        original = _measured_anchor(worker, [.1, 0, .6])
        route = worker.execute_tool("travel_to", {"source_sample_id": original, "height_above_source_m": .18})
        current = worker.robo.state().step
        assert current > 0 and route.result["observation_frames"] == {"current": current, "before": 0}
        assert len(route.images) == 2
        read = worker.execute_tool("measure_objects", {"targets": [{"description": "requested object"}]})
        row = read.result["scene_evidence"][0]
        assert row["current"]["step"] == current and row["before"]["step"] == 0
        assert row["current"]["sample_id"] != original
        assert any(x["step"] == current for x in read.result["numeric_evidence"])
        second = worker.execute_tool("travel_to", {"source_sample_id": row["current"]["sample_id"], "height_above_source_m": .18})
        assert "Only one travel_to" in second.result["error"]
        worker._previews_left = 0
        worker.execute_tool("finish", {"status": "success", "summary": "Post-route surface is measured, not inferred from EEF.", "samples": [row["current"]["sample_id"]]})
        return {"status": "completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 6, 10, scoped=True), out_dir=tmp_path, arm="cells", workspace=tmp_path / "planner", images="on-demand")
    top.policy_deadline = time.perf_counter() + 20
    result = top.execute_tool("coder_4b", {"mode": "travel", "grip": "hold", "subgoal": "Carry to receiver then return a current source-tagged observation."})
    assert result.result["frame_step"] == result.result["observed_state"]["step"]
    assert result.result["entry_frame_step"] == result.result["before_step"] == 0
    assert result.result["numeric_evidence"][0]["step"] == result.result["frame_step"]
    assert result.result["numeric_coverage"]["samples_at_scene_step"] == 1
    assert all(r.tool == "move_to" for r in robo._ledger.records if r.stateful)


def test_inline_finish_after_travel_waits_for_actual_view_without_second_motion(robo, tmp_path, monkeypatch):
    def run(prompt, images, worker, **kwargs):
        sid = _measured_anchor(worker, [.1, 0, .6])
        result = worker.execute_tool("python", {"code": f"robo.travel_to(source_sample_id={sid!r}, height_above_source_m=.18); finish('success', 'Predicted post-route geometry is not an observation.')"})
        assert worker.finish is None and result.result.get("review_required")
        assert len(result.result["post_travel_images"]) == 2 and result.images
        worker._previews_left = 0
        worker.execute_tool("finish", {"status": "stuck", "summary": "Route completed; the supporting base is not visible.", "samples": [], "unknowns": ["Supporting base hidden; no estimate supplied."]})
        return {"status": "completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 6, 10, scoped=True), out_dir=tmp_path, arm="cells", workspace=tmp_path / "planner", images="on-demand")
    top.policy_deadline = time.perf_counter() + 20
    result = top.execute_tool("coder_4b", {"mode": "travel", "grip": "hold", "subgoal": "Carry once and report useful observations or missing evidence."})
    assert result.result["route_status"] == "reached" and result.result["status"] == "reported_stuck"
    assert result.result["grounded_report"]["unknowns"]
    assert all(r.tool == "move_to" for r in robo._ledger.records if r.stateful)


def test_preview_failure_does_not_discard_valid_numerical_evidence(robo, tmp_path, monkeypatch):
    def run(prompt, images, worker, **kwargs):
        worker.numeric_evidence["surface"] = {"sample_id": "surface", "camera": "agentview", "step": 0,
            "axis_quantiles_xyz_m": {"p50": [.1, .2, .9]}}
        worker._previews_left = 0
        worker.numeric_preview = lambda rows: (_ for _ in ()).throw(ValueError("Pixel witness unavailable"))
        worker.execute_tool("finish", {"status": "success", "summary": "Valid statistics remain available.", "samples": ["surface"]})
        return {"status": "completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 6, 10, scoped=True), out_dir=tmp_path, arm="cells", workspace=tmp_path / "planner", images="on-demand")
    top.policy_deadline = time.perf_counter() + 20
    result = top.execute_tool("coder_4b", {"mode": "observe", "subgoal": "Read one surface.", "evidence_images": True})
    assert result.result["numeric_evidence"][0]["sample_id"] == "surface"
    assert result.result["evidence_preview_error"] == "ValueError" and not result.images
    assert not robo._ledger.stateful_calls() and top.finish is None


def test_cached_segment_statistics_and_scene_survive_bounded_feedback_eviction(robo, tmp_path, monkeypatch):
    import numpy as np
    from pyrualean.libero import LiberoRobot, Segment
    def segment(self, prompt, **kwargs):
        index = int(prompt.split()[-1]); col = 5 + index * 10
        return Segment(True, (.1, .2, .9), .8, [col, 1, col + 3, 4], kwargs["camera"], kwargs["step"], None, None)
    monkeypatch.setattr(LiberoRobot, "segment", segment)
    monkeypatch.setattr(LiberoRobot, "world_map", lambda *a, **kw: np.tile([.1, .2, .9], (1024, 1024, 1)))
    def run(prompt, images, worker, **kwargs):
        worker._previews_left = 0
        first = None
        for index in range(8):
            result = worker.execute_tool("measure_objects", {"targets": [{"description": f"candidate {index}"}]})
            if first is None:
                first = result.result["scene_evidence"][0]["current"]["sample_id"]
                assert result.result.get("numeric_evidence"), result.result
        assert first not in [row["current"]["sample_id"] for row in worker.robo._evidence_receipt()]
        original = worker._measure_regions
        worker._measure_regions = lambda args: (_ for _ in ()).throw(AssertionError("Must reuse an already computed source statistic"))
        result = worker.execute_tool("finish", {"status": "success", "summary": "Selected earlier evidence remains source-bound.", "samples": [first]})
        assert not result.result.get("error"), result.result
        worker._measure_regions = original
        return {"status": "completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 6, 10, scoped=True), out_dir=tmp_path, arm="cells", workspace=tmp_path / "planner", images="on-demand")
    top.policy_deadline = time.perf_counter() + 20
    result = top.execute_tool("coder_4b", {"mode": "observe", "subgoal": "Retain the useful earlier observation while inspecting candidates."})
    assert len(result.result.get("numeric_evidence", [])) == 1, result.result
    assert result.result["scene_evidence"][0]["query"] == "candidate 0"
    assert not result.result["grounded_report"]["unresolved_samples"] and not robo._ledger.stateful_calls()


@pytest.mark.parametrize("python_call", [False, True])
def test_hover_intent_rejects_eef_delta_then_uses_measured_source_xy(robo, tmp_path, monkeypatch, python_call):
    # A delta from EEF would be added to the wrong origin by the old vector API.
    def run(prompt, images, worker, **kwargs):
        sid = _measured_anchor(worker, [.123, -.12, .55])
        assert "height_above_source_m" in prompt and "offset_xyz" not in prompt
        previous = robo._ledger.stateful_calls()
        if python_call:
            bad = worker.execute_tool("python", {"code": f"robo.travel_to(source_sample_id={sid!r}, offset_xyz=[.123,-.12,-.13])"})
        else:
            bad = worker.execute_tool("travel_to", {"source_sample_id": sid, "offset_xyz": [.123,-.12,-.13]})
        assert bad.result.get("exception") or bad.result.get("error")
        assert robo._ledger.stateful_calls() == previous
        result = worker.execute_tool("travel_to", {"source_sample_id": sid, "height_above_source_m": .18})
        assert result.result["travel"]["target_xyz"] == pytest.approx([.123,-.12,.73])
        worker.execute_tool("finish", {"status": "success", "summary": "Measured source controls lateral endpoint; contact remains with planner."})
        return {"status": "completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 6, 10, scoped=True), out_dir=tmp_path, arm="cells", workspace=tmp_path / "planner")
    top.policy_deadline = time.perf_counter() + 20
    result = top.execute_tool("coder_4b", {"mode": "travel", "grip": "hold", "subgoal": "Hover .18m above the measured receiver."})
    assert result.result["travel"]["reached"]
    assert all(r.tool == "move_to" and r.kwargs["gripper"] == 1 for r in robo._ledger.records if r.stateful)


def test_numeric_region_reuse_preserves_source_and_exact_filtered_pixels(robo, tmp_path, monkeypatch):
    import numpy as np
    from pyrualean.libero import LiberoRobot, Segment
    monkeypatch.setattr(LiberoRobot, "segment", lambda self, prompt, **kw: Segment(True, (.1,.2,.9), .8, [1,1,3,3], kw["camera"], kw["step"], None, None))
    world = np.tile([.1, .2, .9], (1024, 1024, 1))
    world[1, 1, 2] = 1.1
    monkeypatch.setattr(LiberoRobot, "world_map", lambda *a, **kw: world)
    seen = {}
    def run(prompt, images, worker, **kwargs):
        worker._previews_left = 0
        measured = worker.execute_tool("measure_objects", {"targets": [{"description": "visible object"}]})
        original = measured.result["numeric_evidence"][0]
        result = worker.execute_tool("measure_regions", {"regions": [{"sample_id": original["sample_id"], "fit_plane": True}]})
        assert not result.result["unresolved"]
        alias = result.result["numeric_evidence"][-1]
        assert alias["source_sample_id"] == original["source_sample_id"]
        assert alias["pixel_rows"] == original["pixel_rows"] and alias["pixel_cols"] == original["pixel_cols"]
        assert alias["valid_pixels"] == original["valid_pixels"] and alias["axis_quantiles_xyz_m"] == original["axis_quantiles_xyz_m"]
        subset = worker.execute_tool("measure_regions", {"regions": [{"sample_id": original["source_sample_id"], "filters": {"z_range": [.8,1.]}}]})
        filtered = subset.result["numeric_evidence"][-1]
        assert filtered["valid_pixels"] == 3 and original["valid_pixels"] == 4
        reply = worker.execute_tool("measure_regions", {"regions": [{"sample_id": filtered["sample_id"], "fit_plane": True}]})
        assert not reply.result["unresolved"]
        refit = reply.result["numeric_evidence"][-1]
        assert "plane_fit" in refit and refit["valid_pixels"] == filtered["valid_pixels"]
        assert refit["selection"] == filtered["selection"] and refit["source_sample_id"] == filtered["source_sample_id"]
        assert refit["axis_min_max_xyz_m"] == filtered["axis_min_max_xyz_m"]
        bad = worker.execute_tool("measure_regions", {"regions": [{"sample_id": filtered["sample_id"], "filters": None}]})
        assert "keeps its filters" in bad.result["unresolved"][0]["error"]
        explicit = worker.execute_tool("measure_regions", {"regions": [{"rows": [1, 3], "cols": [1, 3], "filters": {"z_range": [.8, 1.]}}]})
        exact = explicit.result["numeric_evidence"][-1]
        reply = worker.execute_tool("measure_regions", {"regions": [{"sample_id": exact["sample_id"], "fit_plane": True}]})
        assert not reply.result["unresolved"]
        refit = reply.result["numeric_evidence"][-1]
        assert refit["valid_pixels"] == exact["valid_pixels"] == 3 and refit["selection_kind"] == "rectangle"
        assert refit["selection"] == exact["selection"] and "plane_fit" in refit
        worker.execute_tool("finish", {"status": "stuck", "summary": "Subset remains explicit; no silent widening or semantic certification.", "samples": [original["source_sample_id"]]})
        seen["ok"] = True
        return {"status": "completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 6, 10, scoped=True), out_dir=tmp_path, arm="cells", workspace=tmp_path / "planner")
    top.policy_deadline = time.perf_counter() + 20
    result = top.execute_tool("coder_4b", {"mode": "observe", "subgoal": "Use existing measured pixels for one additional statistic."})
    assert seen.get("ok") and result.result["numeric_evidence"][0]["source_sample_id"] == "s1"
    assert not robo._ledger.stateful_calls()


@pytest.mark.parametrize("via_import", [False, True])
def test_routed_geometry_requires_scene_attempt_and_explicit_fallback_but_images_remain_free(robo, tmp_path, monkeypatch, via_import):
    import numpy as np
    from pyrualean.libero import LiberoRobot
    reads = []
    monkeypatch.setattr(LiberoRobot, "world_map", lambda self, *a, **kw: reads.append(self.state().step) or np.ones((2,2,3)))
    def run(prompt, images, worker, **kwargs):
        worker.execute_tool("finish", {"status":"stuck", "summary":"Target part is occluded; no dimensions supplied.", "samples":[], "unknowns":["Part not visible."]})
        return {"status":"completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",6,10,scoped=True,route_observations=True),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner",images="on-demand")
    top.policy_deadline=time.perf_counter()+20
    code=("import robo\n" if via_import else "")+"wm=robo.world_map(); print(wm.shape)"
    first=top.execute_tool("python",{"code":code,"measurement_reason":"Need a current visible support patch."})
    assert first.result["observation_required"]["frame_step"]==0 and not reads
    image=top.execute_tool("python",{"code":"robo.show('wrist'); print(robo.state().gripper_opening)"})
    assert image.images and not image.result.get("exception")
    reply=top.execute_tool("coder_4b",{"mode":"observe","subgoal":"Report visible support patch or unknown."})
    assert reply.result["grounded_report"]["unknowns"]
    still_blocked=top.execute_tool("python",{"code":code})
    assert still_blocked.result["observation_required"] and not reads
    result=top.execute_tool("python",{"code":code,"measurement_reason":"Worker cannot see requested part; one direct view-based batch."})
    assert not result.result.get("exception") and reads==[0]
    assert result.result["measurement_fallback"]["methods"]=={"world_map":1}
    # Continuing the same frame needs no repeated reason or worker handoff.
    repeated=top.execute_tool("python",{"code":code})
    assert not repeated.result.get("exception") and reads==[0,0]
    assert repeated.result["measurement_fallback"]["frame_step"]==0
    assert not robo._ledger.stateful_calls()
    # A grant for the old frame cannot authorize fresh geometry after a motion.
    out=top.execute_tool("python",{"code":"robo.move_to([.1,0,.68]); robo.world_map()", "measurement_reason":"Need current post-motion geometry."})
    assert out.result["observation_required"]["frame_step"]==1 and reads==[0,0]
    top.execute_tool("coder_4b",{"mode":"observe","subgoal":"Return useful current evidence or specific unknown."})
    out=top.execute_tool("python",{"code":code,"measurement_reason":"Current worker evidence remains incomplete; one focused batch."})
    assert not out.result.get("exception") and reads==[0,0,1]


def test_routed_contact_executes_once_and_standalone_worker_receives_actual_before_and_output(robo, tmp_path, monkeypatch):
    calls=[]
    def run(prompt,images,worker,**kwargs):
        calls.append((prompt,images))
        assert "agentview BEFORE the action at step 0" in prompt
        assert "contact_already_ran" in prompt and "move_to" in prompt
        assert "gripper_opening=" in prompt
        worker.execute_tool("finish",{"status":"stuck","summary":"Unknown supporting base; contact outcome is not certified."})
        return {"status":"completed"}
    monkeypatch.setattr("pyrualean.coder.run_openai_agent",run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig("http://localhost:18629/v1",6,10,scoped=True,route_observations=True),out_dir=tmp_path,arm="cells",workspace=tmp_path/"planner",images="on-demand")
    top.policy_deadline=time.perf_counter()+20
    result=top.execute_tool("python",{"code":"robo.move_to([.1,0,.68]); print('contact_already_ran'); robo.world_map()", "measurement_reason":"Need geometry after the action."})
    assert result.result["observation_required"]["frame_step"]==1
    assert "contact_already_ran" in result.result["stdout"]
    assert [r.tool for r in robo._ledger.records if r.stateful]==["move_to"]
    report=top.execute_tool("coder_4b",{"mode":"observe","subgoal":"Compare the current visible scene with before; return unknown for hidden contact."})
    assert len(calls)==1 and len(calls[0][1])==3
    assert report.result["frame_step"]==1 and report.result["before_step"]==0
    assert [r.tool for r in robo._ledger.records if r.stateful]==["move_to"]


def test_routed_scope_leaves_worker_geometry_and_known_contact_available(robo, tmp_path, monkeypatch):
    from pyrualean.libero import LiberoRobot,Segment
    seen=[]
    def segment(self,prompt,**kw):
        seen.append(type(self).__name__)
        return Segment(True,(.1,.2,.6),.8,[1,1,3,3],kw['camera'],kw['step'],None,None)
    monkeypatch.setattr(LiberoRobot,'segment',segment)
    def run(prompt,images,worker,**kwargs):
        result=worker.execute_tool('measure_objects',{'targets':[{'description':'visible candidate'}]})
        assert result.result['scene_evidence'][0]['current']['found']
        worker._previews_left=0
        worker.execute_tool('finish',{'status':'success','summary':'Visible candidate only; contact left to planner.'})
        return {'status':'completed'}
    monkeypatch.setattr('pyrualean.coder.run_openai_agent',run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig('http://localhost:18629/v1',6,10,scoped=True,route_observations=True),out_dir=tmp_path,arm='cells',workspace=tmp_path/'planner')
    top.policy_deadline=time.perf_counter()+20
    reply=top.execute_tool('coder_4b',{'mode':'observe','subgoal':'Identify candidate without contact.'})
    assert seen==['_SubgoalRobot'] and reply.result['scene_evidence'][0]['current']['found']
    out=top.execute_tool('python',{'code':"robo.move_to([.1,0,.68]); print(robo.state().eef_pos)"})
    assert not out.result.get('exception') and robo._ledger.stateful_calls()==1


def test_routed_cli_flag_requires_scoped_coder_and_preserves_existing_defaults():
    import argparse
    from pyrualean.coder import add_coder_args,coder_config
    parser=argparse.ArgumentParser();add_coder_args(parser)
    with pytest.raises(SystemExit):coder_config(parser,parser.parse_args(['--coder-route-observations']))
    with pytest.raises(SystemExit):coder_config(parser,parser.parse_args(['--coder-base-url','http://localhost:18629/v1','--coder-route-observations']))
    c=coder_config(parser,parser.parse_args(['--coder-base-url','http://localhost:18629/v1','--coder-scoped','--coder-route-observations']))
    assert c.route_observations and c.scoped
    c=coder_config(parser,parser.parse_args(['--coder-base-url','http://localhost:18629/v1','--coder-scoped']))
    assert not c.route_observations



def test_repeated_missing_guide_query_yields_unknown_with_original_citations(robo, tmp_path, monkeypatch):
    guides=tmp_path/'planner/guides';guides.mkdir(parents=True)
    (guides/'generic.md').write_text('# Grip\nPreserve the selected grip during coarse travel.\n')
    count=[]
    def run(prompt,images,worker,**kwargs):
        first=worker.execute_tool('search_guides',{'query':'preserve grip'})
        assert first.result['excerpts']
        for index in range(60):
            result=worker.execute_tool('search_guides',{'query':'unavailable_hidden_support_rule'})
            count.append(index)
            if worker.finish: break
        assert len(count)==3 and result.result['read_repeat_stop']['tool']=='search_guides'
        return {'status':'completed'}
    monkeypatch.setattr('pyrualean.coder.run_openai_agent',run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig('http://localhost:18629/v1',6,10,scoped=True),out_dir=tmp_path,arm='cells',workspace=tmp_path/'planner')
    top.policy_deadline=time.perf_counter()+20
    out=top.execute_tool('coder_4b',{'mode':'lookup','subgoal':'Find supplied rules, or return missing-rule uncertainty.'})
    assert len(count)==3 and out.result['status']=='reported_stuck'
    assert out.result['read_repeat_stop']['identical_requests']==3
    assert out.result['guide_excerpts'][0]['source']=='generic.md'
    assert not robo._ledger.stateful_calls() and top.finish is None


def test_repeated_measurement_guard_is_frame_bound_and_never_replays_motion(robo, tmp_path, monkeypatch):
    import numpy as np
    from pyrualean.libero import LiberoRobot,Segment
    monkeypatch.setattr(LiberoRobot,'segment',lambda self,prompt,**kw:Segment(True,(.1,0,.6),.8,[1,1,3,3],kw['camera'],kw['step'],None,None))
    monkeypatch.setattr(LiberoRobot,'world_map',lambda *a,**kw:np.tile([.1,0,.6],(1024,1024,1)))
    seen=[]
    def run(prompt,images,worker,**kwargs):
        args={'targets':[{'description':'visible receiver'}]}
        for _ in range(2):out=worker.execute_tool('measure_objects',args)
        sid=out.result['scene_evidence'][0]['current']['sample_id']
        worker.execute_tool('travel_to',{'source_sample_id':sid,'height_above_source_m':.18})
        for _ in range(2):worker.execute_tool('measure_objects',args)
        assert worker.finish is None and worker.read_repeat_stop is None
        worker.execute_tool('measure_objects',args)
        assert worker.finish['status']=='stuck' and worker.read_repeat_stop['identical_requests']==3
        seen.append(worker.robo.state().step)
        return {'status':'completed'}
    monkeypatch.setattr('pyrualean.coder.run_openai_agent',run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig('http://localhost:18629/v1',6,10,scoped=True),out_dir=tmp_path,arm='cells',workspace=tmp_path/'planner')
    top.policy_deadline=time.perf_counter()+20
    out=top.execute_tool('coder_4b',{'mode':'travel','grip':'hold','subgoal':'Hover once, then return useful current readonly evidence.'})
    assert seen and out.result['read_repeat_stop']['frame_steps'][0]==seen[0]
    assert out.result['route_status']=='reached' and out.result['status']=='reported_stuck'
    assert all(r.tool=='move_to' and r.kwargs['gripper']==1 for r in robo._ledger.records if r.stateful)
    assert top.finish is None



def test_saved_same_frame_region_can_be_reused_across_delegations_but_not_as_stale_current(robo,tmp_path,monkeypatch):
    import numpy as np
    from pyrualean.libero import LiberoRobot,Segment
    sam=[];seen=[]
    def segment(self,prompt,**kw):
        sam.append(kw['step']);return Segment(True,(.1,.2,.9),.8,[1,1,3,3],kw['camera'],kw['step'],None,None)
    monkeypatch.setattr(LiberoRobot,'segment',segment)
    monkeypatch.setattr(LiberoRobot,'world_map',lambda *a,**kw:np.tile([.1,.2,.9],(1024,1024,1)))
    def run(prompt,images,worker,**kwargs):
        worker._previews_left=0
        if not seen:worker.execute_tool('measure_objects',{'targets':[{'description':'visible source'}]})
        result=worker.execute_tool('measure_regions',{'regions':[{'sample_id':'s1','filters':{'z_range':[.85,None]}}]})
        seen.append(result.result)
        samples=[result.result['numeric_evidence'][-1]['sample_id']]if not result.result['unresolved']else[]
        worker.execute_tool('finish',{'status':'success' if samples else 'stuck','summary':'Report source-bound statistics or uncertainty.','samples':samples})
        return {'status':'completed'}
    monkeypatch.setattr('pyrualean.coder.run_openai_agent',run)
    top=CoderPlannerToolkit(robo,coder=CoderConfig('http://localhost:18629/v1',6,10,scoped=True),out_dir=tmp_path,arm='cells',workspace=tmp_path/'planner')
    top.policy_deadline=time.perf_counter()+20
    args={'mode':'observe','subgoal':'Read a visible source or reuse an exact unchanged-frame reference.'}
    top.execute_tool('coder_4b',args)
    out=top.execute_tool('coder_4b',args)
    assert sam==[0] and len(seen)==2 and not seen[1]['unresolved']
    assert out.result['numeric_evidence'][0]['source_sample_id']=='s1'
    assert out.result['numeric_evidence'][0]['selection']['z_range']==[.85,None]
    assert out.result['numeric_evidence'][0]['valid_pixels']==4 and out.result['scene_evidence'][0]['current']['step']==0
    top.execute_tool('python',{'code':'robo.move_to([.1,0,.68])'})
    out=top.execute_tool('coder_4b',args)
    assert sam==[0] and len(seen)==3 and seen[2]['unresolved']
    assert out.result['frame_step']==1 and not out.result.get('numeric_evidence')
    assert [r.tool for r in robo._ledger.records if r.stateful]==['move_to']


def test_travel_verified_destination_rejects_wrong_instance_and_stale_reference(robo, tmp_path, monkeypatch):
    calls = []
    def run(prompt, images, worker, **kwargs):
        if not calls:
            destination = _measured_anchor(worker, [.2, .1, .52])
            calls.append(destination)
            worker.execute_tool("finish", {"status": "success", "summary": "Receiver candidate."})
        else:
            destination = calls[0]
            assert f"verified destination {destination}" in prompt
            # A new current sample of the payload is valid evidence but cannot replace the receiver.
            wrong = _measured_anchor(worker, [-.1, -.1, .54], query="held item")
            assert wrong != destination
            before = robo._ledger.stateful_calls()
            bad = worker.execute_tool("travel_to", {"source_sample_id": wrong, "height_above_source_m": .18})
            assert "verified destination sample" in bad.result["error"]
            assert before == robo._ledger.stateful_calls()
            move = worker.execute_tool("travel_to", {"source_sample_id": destination, "height_above_source_m": .18})
            assert move.result["travel"]["target_xyz"] == pytest.approx([.2, .1, .70])
            calls.append(wrong)
        return {"status": "completed"}

    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 6, 10, scoped=True),
                              out_dir=tmp_path, arm="cells", workspace=tmp_path / "planner")
    top.policy_deadline = time.perf_counter() + 20
    top.execute_tool("coder_4b", {"mode": "observe", "subgoal": "Find the receiver."})
    args = {"mode": "travel", "grip": "hold", "subgoal": "Hover above the receiver.",
            "destination_sample_id": calls[0]}
    good = top.execute_tool("coder_4b", args)
    assert good.result["travel"]["reached"]
    before = robo._ledger.stateful_calls()
    stale = top.execute_tool("coder_4b", args)
    assert stale.result["status"] == "destination_unavailable"
    assert stale.result["route_status"] == "not_executed" and len(calls) == 2
    assert robo._ledger.stateful_calls() == before


def test_exact_contact_measurement_is_one_cell_and_does_not_unlock_routine_geometry(robo, tmp_path, monkeypatch):
    from pyrualean.libero import LiberoRobot
    reads = []
    monkeypatch.setattr(LiberoRobot, "world_map", lambda self, *a, **kw: reads.append(self.state().step))
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 6, 10, scoped=True,
                                                     route_observations=True),
                              out_dir=tmp_path, arm="cells", workspace=tmp_path / "planner")
    top.policy_deadline = time.perf_counter() + 20
    code = "robo.world_map()"
    missing = top.execute_tool("python", {"code": code, "contact_geometry": True})
    assert "measurement_reason" in missing.result["error"] and not reads
    direct = top.execute_tool("python", {"code": code, "contact_geometry": True,
                                          "measurement_reason": "Calibrate finger-tip clearance for the next grasp."})
    assert reads == [0] and direct.result["measurement_fallback"]["scope"] == "contact_geometry"
    routine = top.execute_tool("python", {"code": code, "measurement_reason": "Locate nearby objects."})
    assert routine.result["observation_required"] and reads == [0]
    assert not top.delegations and not robo._ledger.stateful_calls()


def test_routed_travel_binds_destination_description_not_payload(robo, tmp_path, monkeypatch):
    runs = []
    def run(prompt, images, worker, **kwargs):
        runs.append(prompt)
        assert 'The only allowed travel destination is "visible receiver".' in prompt
        bad_id = _measured_anchor(worker, [-.1, -.1, .54], query="held payload")
        before = robo._ledger.stateful_calls()
        bad = worker.execute_tool("travel_to", {"source_sample_id": bad_id, "height_above_source_m": .18})
        assert "exact planner destination" in bad.result["error"]
        assert before == robo._ledger.stateful_calls()
        good_id = _measured_anchor(worker, [.20, .10, .52], query="visible receiver")
        good = worker.execute_tool("travel_to", {"source_sample_id": good_id, "height_above_source_m": .18})
        assert good.result["travel"]["target_xyz"] == pytest.approx([.2, .1, .70])
        return {"status": "completed"}

    monkeypatch.setattr("pyrualean.coder.run_openai_agent", run)
    top = CoderPlannerToolkit(robo, coder=CoderConfig("http://localhost:18629/v1", 6, 10, scoped=True,
                                                     route_observations=True),
                              out_dir=tmp_path, arm="cells", workspace=tmp_path / "planner")
    top.policy_deadline = time.perf_counter() + 20
    args = {"mode": "travel", "grip": "hold", "subgoal": "Carry the held payload over the receiver."}
    assert "requires destination" in top.execute_tool("coder_4b", args).result["error"]
    assert not runs and not robo._ledger.stateful_calls()
    good = top.execute_tool("coder_4b", args | {"destination": "visible receiver"})
    assert good.result["travel"]["reached"] and good.result["travel"]["destination_query"] == "visible receiver"
