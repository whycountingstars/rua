"""Offline CLI commands."""

from __future__ import annotations

import json

from pyrualean.cli import main


def test_api_and_prompt_render_offline(capsys):
    assert main(["api"]) == 0
    assert "robo.move_to(" in capsys.readouterr().out
    assert main(["prompt", "--system-only"]) == 0
    out = capsys.readouterr().out
    assert "# Operating knowledge" in out and "def run(robo)" in out


def test_summarize_reads_result_dirs(tmp_path, capsys):
    directory = tmp_path / "ep"
    directory.mkdir()
    (directory / "result.json").write_text(
        json.dumps(
            {
                "schema": "pyrualean-episode-v2",
                "suite": "libero_10",
                "task": 0,
                "seed": 1,
                "environment_success": False,
                "status": "error",
                "calls": 3,
                "env_steps": 40,
                "policy_wall_s": 12.5,
                "error": {"type": "ValueError", "message": "bad"},
            }
        )
    )
    assert main(["summarize", str(directory), "--json"]) == 0
    out = capsys.readouterr().out
    assert "libero_10:0" in out and '"native_sr": 0.0' in out


def test_provider_overrides_shape():
    from pyrualean.generate import provider_overrides

    assert provider_overrides(None, None) == []
    overrides = provider_overrides("https://gw.example.com", "MY_KEY")
    joined = " ".join(overrides)
    assert 'model_provider="pyrualean"' in joined
    assert 'model_providers.pyrualean.base_url="https://gw.example.com/v1"' in joined
    assert 'model_providers.pyrualean.wire_api="responses"' in joined
    assert 'model_providers.pyrualean.env_key="MY_KEY"' in joined


def test_play_cli_forwards_worker_decoder_to_episode_process(tmp_path,monkeypatch):
    from pyrualean import cli,play
    observed=[]
    def episode(cell,out_dir,**kwargs):
        observed.append(kwargs["coder"])
        result={"status":"completed","environment_success":True}
        (out_dir/"result.json").write_text(json.dumps(result))
        return result
    def run_host(argv,**kwargs):
        assert argv[1:3]==["-m","pyrualean.play"]
        assert "--coder-no-thinking" in argv and "--coder-appearance-evidence" in argv and "--coder-route-observations" in argv
        return play.main(argv[3:])
    monkeypatch.setattr(play,"play_episode",episode);monkeypatch.setattr(cli,"run_host",run_host)
    assert main(["play","--arm","cells","--suite","libero_object_swap","--task","2","--out",str(tmp_path),
        "--coder-base-url","http://localhost:18829/v1","--coder-scoped","--coder-no-thinking","--coder-appearance-evidence","--coder-route-observations",
        "--coder-max-cells","6","--coder-budget-s","600"])==0
    assert len(observed)==1 and observed[0].thinking is False and observed[0].scoped is True
    assert observed[0].max_cells==6 and observed[0].budget_s==600 and observed[0].appearance_evidence is True
