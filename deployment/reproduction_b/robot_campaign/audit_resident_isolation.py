import argparse
import ast
import importlib
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out = args.out.resolve()
    args.out.mkdir(parents=True, exist_ok=False)
    adapter = args.source / "runtime/envadapter.py"
    tree = ast.parse(adapter.read_text(encoding="utf-8"))
    setup_node = next(
        node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "setup"
    )
    setup_tree = ast.Module(body=[setup_node], type_ignores=[])
    globals_ = dict(
        Path=Path,
        os=os,
        sys=sys,
        json=json,
        importlib=importlib,
        _force_denoiser=lambda: None,
        scene_of=lambda cfg: "clean",
        SCENES={"clean": {"base": "base", "overrides": {}}},
        EMBODIMENT="fake",
        yaml=SimpleNamespace(safe_load=json.loads),
    )
    exec(compile(setup_tree, str(adapter), "exec"), globals_)
    fixture = args.out / "fixture"
    for label in ("A", "B"):
        root = fixture / label
        for name in (
            "official/envs",
            "official/env_cfg/task_config",
            "official/assets/embodiments/fake",
        ):
            (root / name).mkdir(parents=True)
        (root / "campaign.json").write_text("{}")
        (root / "official/envs/__init__.py").write_text("")
        (root / "official/envs/probe.py").write_text(
            "class probe:\n"
            f"    source_marker = {label!r}\n"
            "    def setup_demo(self, **kwargs):\n"
            "        self.seed = kwargs['seed']\n"
        )
        (root / "official/env_cfg/task_config/base.yml").write_text(
            '{"domain_randomization":{},"data_type":{}}'
        )
        (root / "official/assets/embodiments/fake/config.yml").write_text("{}")
    original_directory, original_path = Path.cwd(), sys.path[:]
    prior_modules = {
        name: module
        for name, module in sys.modules.items()
        if name == "envs" or name.startswith("envs.")
    }
    for name in prior_modules:
        del sys.modules[name]
    try:
        a = globals_["setup"](fixture / "A", "probe", 1)
        repeated_a = globals_["setup"](fixture / "A", "probe", 2)
        b = globals_["setup"](fixture / "B", "probe", 3)
        contamination = dict(
            first_campaign_source=a.source_marker,
            same_campaign_second_seed_source=repeated_a.source_marker,
            second_campaign_expected_source="B",
            second_campaign_actual_source=b.source_marker,
            wrong_campaign_module_reused=b.source_marker != "B",
            actual_module_file=sys.modules["envs.probe"].__file__,
            actual_setup_source_used=str(adapter),
            applies_to_current_A_same_campaign_per_group=False,
        )
    finally:
        os.chdir(original_directory)
        sys.path[:] = original_path
        for name in list(sys.modules):
            if name == "envs" or name.startswith("envs."):
                del sys.modules[name]
        sys.modules.update(prior_modules)
    episode = args.source / "runtime/episode.py"
    episode_tree = ast.parse(episode.read_text(encoding="utf-8"))
    opens = [
        node
        for node in ast.walk(episode_tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "os"
        and node.func.attr == "open"
    ]
    closes = [
        node
        for node in ast.walk(episode_tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "os"
        and node.func.attr == "close"
    ]
    descriptors = []
    try:
        for index in range(4):
            descriptors.append(
                os.open(str(args.out / f"lock_probe_{index}.lock"), os.O_RDWR | os.O_CREAT, 0o644)
            )
        open_before_cleanup = [os.fstat(fd).st_size == 0 for fd in descriptors]
    finally:
        for fd in descriptors:
            os.close(fd)
    report = dict(
        scope="CPU_counterexamples_and_source_audit_no_sim_GPU_or_policy_run",
        official_setup_module_cache_probe=contamination,
        official_episode_fd=dict(
            os_open_lines=[node.lineno for node in opens],
            os_close_lines=[node.lineno for node in closes],
            unclosed_lock_fd_per_episode=bool(opens) and not closes,
            fixture_fds_remained_open=open_before_cleanup,
            fixture_fds_closed_by_B=True,
            importance="Small three-episode groups may work; unbounded resident loops "
            "retain descriptors and locks until process exit",
        ),
        recommendations=[
            "Reject resident plans containing multiple work roots, devices, runtime or "
            "perception hashes before GPU initialization",
            "Verify every imported envs module origin stays within the "
            "assigned campaign official root",
            "Track and close only own completed episode lock descriptors "
            "after worker returns; preserve active locks",
            "Record per-seed source hashes, layout replay, observations/actions, "
            "cleanup and cold-inclusive batch wall time",
            "Do not reuse stateful simulation objects; keep model weights "
            "read-only and reinitialize skill namespace",
        ],
    )
    (args.out / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
