"""Task-local paths and rendering configuration, shared by deployment tools."""

import os
import sys
from pathlib import Path

ROOT = Path(os.environ.get("RUA_LOCAL_ROOT", str(Path(__file__).absolute().parents[1])))


def configure():
    rpent = ROOT / "external/RPent"
    os.environ["RPENT_ROOT"] = str(rpent)
    os.environ["RPENT_REPO_ROOT"] = str(rpent)
    os.environ["LIBERO_TYPE"] = "pro"
    os.environ["ROBOT_PLATFORM"] = "LIBERO"
    os.environ["MUJOCO_GL"] = "wgl" if os.name == "nt" else "egl"
    os.environ["PYOPENGL_PLATFORM"] = "win32" if os.name == "nt" else "egl"
    os.environ["PYTHONUTF8"] = "1"
    for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[key] = "4"
    paths = [
        str(ROOT / "src"),
        str(rpent),
        str(ROOT / "external/LIBERO-PRO"),
        str(ROOT / "external/LIBERO"),
    ]
    old = os.environ.get("PYTHONPATH")
    os.environ["PYTHONPATH"] = os.pathsep.join(paths + ([old] if old else []))
    sys.path[:0] = paths
    config = ROOT / "deployment/libero_config"
    config.mkdir(parents=True, exist_ok=True)
    os.environ["LIBERO_CONFIG_PATH"] = str(config)
    # Avoid locale-dependent writes in the upstream config initializer.
    import yaml

    package = ROOT / "external/LIBERO-PRO/liberopro/liberopro"
    values = {
        "benchmark_root": package.as_posix(),
        "bddl_files": (package / "bddl_files").as_posix(),
        "init_states": (package / "init_files").as_posix(),
        "assets": (package / "assets").as_posix(),
        "datasets": (ROOT / "deployment/datasets").as_posix(),
    }
    (config / "config.yaml").write_text(yaml.safe_dump(values), encoding="utf-8")
    # A cold Windows worker imports torch/robosuite and JIT-compiles controllers.
    from rpent.robots.components.env_client_base import BaseEnvClient

    BaseEnvClient._TIMEOUT_S = {**BaseEnvClient._TIMEOUT_S, "env.reset": 480.0}
