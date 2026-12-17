"""Apply narrowly scoped Windows compatibility edits to pinned checkouts."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def replace_once(path, before, after):
    text = path.read_text(encoding="utf-8")
    if after in text:
        return
    if text.count(before) != 1:
        raise RuntimeError(f"Unexpected source version: {path}")
    path.write_text(text.replace(before, after), encoding="utf-8", newline="\n")


def main():
    if os.name != "nt":
        raise SystemExit("This deployment profile is for Windows.")
    rpent = ROOT / "external/RPent"
    memory = rpent / "rpent/memory/manager.py"
    replace_once(memory, "import fcntl\n", "import portalocker as fcntl\n")
    replace_once(
        memory, "fcntl.flock(lock_file, fcntl.LOCK_EX)", "fcntl.lock(lock_file, fcntl.LOCK_EX)"
    )
    replace_once(
        memory,
        'f"{ids[memory_id].relative_to(root)}"',
        'f"{ids[memory_id].relative_to(root).as_posix()}"',
    )
    spec = rpent / "robots/libero/robot_spec.py"
    replace_once(spec, "import argparse\nimport sys", "import argparse\nimport os\nimport sys")
    replace_once(spec, '"MUJOCO_GL": "egl",', '"MUJOCO_GL": "wgl" if os.name == "nt" else "egl",')
    env_server = rpent / "robots/libero/env_server.py"
    replace_once(
        env_server,
        "    facade = LiberoEnvFacade(\n        raw_env,",
        "    # Initialize Windows render workers before HTTP and stdin-watch threads.\n"
        '    if os.name == "nt":\n        raw_env.reset()\n'
        "    facade = LiberoEnvFacade(\n        raw_env,",
    )
    replace_once(
        env_server,
        '                "horizon": max_episode_steps,',
        '                "horizon": max_episode_steps + 15,  # RLinf reset settling steps',
    )
    domain = ROOT / "external/LIBERO-PRO/liberopro/liberopro/envs/bddl_base_domain.py"
    replace_once(
        domain,
        "os.path.dirname(os.path.realpath(__file__))",
        "os.path.dirname(os.path.abspath(__file__))",
    )
    # Keep the inherited process-specific Windows DLL and temporary-directory setup.
    play = ROOT / "src/pyrualean/play.py"
    replace_once(
        play,
        '_AGENT_ENV_KEEP = (\n    "PATH",',
        '_AGENT_ENV_KEEP = (\n    "SYSTEMROOT",\n    "WINDIR",\n    "USERPROFILE",\n'
        '    "APPDATA",\n    "LOCALAPPDATA",\n    "TEMP",\n    "TMP",\n'
        '    "COMSPEC",\n    "PATHEXT",\n    "PATH",',
    )
    print("WINDOWS_COMPAT_APPLIED")


if __name__ == "__main__":
    main()
