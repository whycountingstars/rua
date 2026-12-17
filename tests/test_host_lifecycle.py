import importlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


def exercise(host, robot, case, tmp_path, monkeypatch):
    events = []
    policy = tmp_path / "input.py"
    policy.write_text("def run(robo):\n    return None\n", encoding="utf-8")
    out = tmp_path / "episode"

    class Toolkit:
        def solved(self):
            return case == "native_success"

        def close(self):
            events.append("close")

    class Daemon:
        def __init__(self, name):
            self.name = name

        def stop(self):
            events.append(self.name)

    toolkit = Toolkit()

    def boot(cell, output, **options):
        events.append(("boot", options))
        if case == "boot_error":
            raise ValueError("boot failed")
        return toolkit, [Daemon("first"), Daemon("second")]

    def load(*args, **kwargs):
        if case == "load_error":
            raise host.PolicyLoadError("bad policy")
        return lambda robo: None

    def run(*args, **kwargs):
        if case == "interrupted":
            raise KeyboardInterrupt("stopped")
        if case == "host_error":
            raise RuntimeError("host broke")
        print("policy output")
        failed = case == "policy_error"
        return SimpleNamespace(
            status="error" if failed else "success", reason="exception" if failed else None,
            elapsed_s=2.0, error_type="ValueError" if failed else None,
            error_message="bad action" if failed else None, traceback="trace" if failed else None,
        )

    backend = SimpleNamespace(solved=toolkit.solved, env_steps=lambda: 17)
    monkeypatch.setattr(host, "boot", boot)
    monkeypatch.setattr(host, "RpentBackend", lambda toolkit: backend)
    if robot == "robotwin":
        monkeypatch.setattr(host, "make_backend", lambda toolkit: backend)
    monkeypatch.setattr(host, "resolve_rpent_root", lambda root: Path("checkout"))
    monkeypatch.setattr(host, "dump_card", lambda *a: SimpleNamespace(task_language="task"))
    monkeypatch.setattr(host, "render_prompt", lambda *a, **k: SimpleNamespace(
        text=lambda: "prompt", images=["view.png"]))
    monkeypatch.setattr(host, "load_policy", load)
    monkeypatch.setattr(host, "run_policy", run)
    monkeypatch.setattr(host, "_install_sigterm", lambda: events.append("signal"))
    cell = host.Cell("test", 0 if robot == "libero" else "task", 3)
    options = {} if robot == "libero" else {"boot_options": {"memory_dir": "memory"}}
    result = host.run_episode(policy, cell, out, timeout_s=12.0, rpent_root="root", **options)
    return result, events, out


@pytest.mark.parametrize("robot", ["libero", "robotwin", "robocasa"])
@pytest.mark.parametrize("case", [
    "native_success", "claimed_success", "policy_error", "load_error",
    "boot_error", "interrupted", "host_error",
])
def test_host_records_native_outcome_errors_and_cleanup(robot, case, tmp_path, monkeypatch):
    host = importlib.import_module(f"pyrualean.hosts.rpent_{robot}")
    result, events, out = exercise(host, robot, case, tmp_path, monkeypatch)
    assert json.loads((out / "result.json").read_text(encoding="utf-8")) == result
    assert (out / "calls.jsonl").exists()
    assert (out / "policy.py").read_bytes() == (tmp_path / "input.py").read_bytes()
    assert result["environment_success"] is (case == "native_success")
    assert result["timeout_s"] == 12.0
    assert result["calls"] == result["stateful_calls"] == result["env_steps"] == 0
    if case == "boot_error":
        assert result["status"] == "boot_error"
        assert result["error"] == {"type": "ValueError", "message": "boot failed"}
        assert result["notes"] == ["host failed before the policy started"]
        assert len(events) == 1
    else:
        assert events[-3:] == ["close", "second", "first"]
        assert (out / "prompt.txt").read_text(encoding="utf-8") == "prompt"
        assert (out / "workspace").is_dir()
        if case == "load_error":
            assert result["reason"] == "load"
            assert result["error"]["type"] == "PolicyLoadError"
        elif case == "interrupted":
            assert result["reason"] == "interrupted"
            assert result["error"]["type"] == "KeyboardInterrupt"
        elif case == "host_error":
            assert result["error"]["type"] == "RuntimeError"
        else:
            assert result["env_steps_total"] == 17
            assert result["policy_wall_s"] == 2.0
            assert (out / "policy_output.txt").read_text(encoding="utf-8") == "policy output\n"
    if robot == "libero":
        assert "robot" not in result
        assert "libero_type" in result["host"]
    else:
        assert result["robot"] == robot
        assert result["host"]["boot_options"] == {"memory_dir": "memory"}
