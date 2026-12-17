import argparse
import ast
import hashlib
import json
import os
import re
import shlex
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).absolute().parents[3]
REMOTE = "/home/wangxiaoyu/rua/online_dec09"
PYTHON = "/mnt/conda/wangxiaoyu/rua/env/bin/python"
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from remote_207 import node_connection  # noqa: E402


def command(node, code, timeout=60, stdin_text=None):
    stdin, stdout, stderr = node.exec_command(code, timeout=timeout)
    if stdin_text is not None:
        stdin.write(stdin_text)
    stdin.channel.shutdown_write()
    result = dict(
        exit=stdout.channel.recv_exit_status(),
        stdout=stdout.read().decode(),
        stderr=stderr.read().decode(),
    )
    if result["exit"]:
        raise RuntimeError(json.dumps(result))
    return result


def stage(node, out):
    source = ROOT / "external/LIBERO-PRO"
    package = source / "liberopro/liberopro"
    mapping = ast.literal_eval(
        ast.parse((package / "benchmark/libero_suite_task_map.py").read_text()).body[0].value
    )
    categories = set()
    for task in (3, 4, 7, 9):
        text = (
            package / "bddl_files/libero_10" / (mapping["libero_10"][task] + ".bddl")
        ).read_text()
        for section in ("objects", "fixtures"):
            block = text.split(f"(:{section}", 1)[1].split(")", 1)[0]
            categories.update(re.findall(r"-\s+([a-zA-Z0-9_]+)", block))
    files = set()
    assets = package / "assets"
    for folder in assets.glob("*/*"):
        if folder.is_dir() and folder.name in categories:
            files.update(p for p in folder.rglob("*") if p.is_file())
    files.update(p for p in (assets / "textures").rglob("*") if p.is_file())
    files.update((assets / "scenes").glob("*.xml"))
    for path in source.rglob("*"):
        if (
            path.is_file()
            and path.suffix in {".py", ".bddl", ".pruned_init"}
            and ".git" not in path.parts
        ):
            files.add(path)
    runtime = [
        p
        for p in (ROOT / "deployment/local_rua").rglob("*")
        if p.is_file() and p.suffix in {".py", ".json"} and "__pycache__" not in p.parts
    ]
    runtime += [ROOT / f"deployment/{name}" for name in ("local_env.py", "config.json")]
    runtime += [ROOT / f"deployment/hybrid/{name}.py" for name in ("simulation", "onnx_locator")]
    archive_path = out / "source.tar.gz"
    with tarfile.open(archive_path, "w:gz", compresslevel=3) as archive:
        for path in sorted(files):
            archive.add(path, arcname="external/LIBERO-PRO/" + path.relative_to(source).as_posix())
        for path in runtime:
            archive.add(path, arcname=path.relative_to(ROOT).as_posix())
    digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    report = dict(
        sha256=digest,
        bytes=archive_path.stat().st_size,
        asset_categories=sorted(categories),
        runtime_files=len(runtime),
        libero_files=len(files),
    )
    (out / "package.json").write_text(json.dumps(report, indent=2))
    command(node, "mkdir -p " + REMOTE)
    with node.open_sftp() as sftp:
        sftp.put(str(archive_path), REMOTE + "/source.tar.gz")
    script = f"""
import hashlib,pathlib,tarfile
r=pathlib.Path({REMOTE!r})
assert hashlib.sha256((r/'source.tar.gz').read_bytes()).hexdigest()=={digest!r}
with tarfile.open(r/'source.tar.gz') as a: a.extractall(r,filter='data')
link=r/'external/RPent'
if not link.exists():
 link.symlink_to('/home/wangxiaoyu/rua/RPent',target_is_directory=True)
(r/'deployment/libero_config').mkdir(exist_ok=True)
(r/'deployment/libero_config/config.yaml').write_text('{{}}')
print('REMOTE_STAGE_OK')
"""
    result = command(node, "python3 -u -", stdin_text=script)
    print(json.dumps({**report, **result}), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["stage", "probe", "run", "status", "fetch"])
    parser.add_argument("--job", default="A_remote_dev_v1")
    parser.add_argument("--mode", choices=["staged", "reactive", "vla_only"], default="staged")
    parser.add_argument("--suite", default="libero_10")
    parser.add_argument("--task", type=int, default=7)
    parser.add_argument("--budget-s", type=int, default=600)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"A_[A-Za-z0-9_]+", args.job):
        parser.error("Invalid job name")
    args.out.mkdir(parents=True, exist_ok=True)
    with node_connection("207") as node:
        transport = node.get_transport()
        transport.set_keepalive(5)
        if args.action == "stage":
            return stage(node, args.out)
        env = dict(
            RUA_LOCAL_ROOT=REMOTE,
            PYTHONPATH="/home/wangxiaoyu/rua/worker_b8/sim_deps",
            MUJOCO_GL="egl",
            PYOPENGL_PLATFORM="egl",
            CUDA_VISIBLE_DEVICES="0",
            MUJOCO_EGL_DEVICE_ID="0",
            ROBOSUITE_EGL_DEVICE_ID="0",
            OMP_NUM_THREADS="4",
            OPENBLAS_NUM_THREADS="4",
            MKL_NUM_THREADS="4",
        )
        if args.action == "probe":
            code = (
                "import numpy,robosuite,mujoco;"
                "print(numpy.__version__,robosuite.__version__,mujoco.__version__)"
            )
            prefix = " ".join(f"{k}={shlex.quote(v)}" for k, v in env.items())
            result = command(node, f"env {prefix} {PYTHON} -c " + shlex.quote(code))
        elif args.action == "run":
            run = REMOTE + "/runs/" + args.job
            child_args = [
                PYTHON,
                "-u",
                REMOTE + "/deployment/local_rua/runtime/online_pipeline.py",
                "--mode",
                args.mode,
                "--suite",
                args.suite,
                "--task",
                str(args.task),
                "--max-steps",
                "1000",
                "--budget-s",
                str(args.budget_s),
                "--out",
                run,
            ]
            env["OPENAI_API_KEY"] = os.environ.get("OPENAI_API_KEY", "")
            payload = json.dumps(dict(env=env, args=child_args))
            launcher = f"""import json,os,subprocess,sys,pathlib
p=json.loads(sys.stdin.readline());root=pathlib.Path({REMOTE!r});run=root/'runs'/{args.job!r}
assert not run.exists()
(root/'runs').mkdir(exist_ok=True)
with (root/'runs'/({args.job!r}+'.log')).open('wb') as log:
 child_args=['timeout','--signal=TERM','--kill-after=20s',{str(args.budget_s + 180)!r}]+p['args']
 child=subprocess.Popen(child_args,cwd=root,env={{**os.environ,**p['env']}},
  stdout=log,stderr=log,start_new_session=True,stdin=subprocess.DEVNULL)
print(json.dumps({{'pid':child.pid,'job':{args.job!r}}}))
"""
            result = command(node, "python3 -c " + shlex.quote(launcher), stdin_text=payload + "\n")
        elif args.action == "status":
            script = f"""import json,pathlib
r=pathlib.Path({REMOTE!r})/'runs';p=r/({args.job!r}+'.log');result=r/{args.job!r}/'result.json'
value=json.loads(result.read_text()) if result.exists() else None
print(json.dumps({{'log':p.read_text()[-5000:] if p.exists() else None,'result':value}}))
"""
            result = command(node, "python3 -u -", stdin_text=script)
        else:
            script = f"""import tarfile
from pathlib import Path
r=Path({REMOTE!r})/'runs'/{args.job!r}
with tarfile.open(str(r)+'.tar.gz','w:gz') as archive:
 archive.add(r,arcname=r.name)
print('PACKED')
"""
            command(node, "python3 -u -", stdin_text=script)
            with node.open_sftp() as sftp:
                sftp.get(REMOTE + "/runs/" + args.job + ".tar.gz", str(args.out / "run.tar.gz"))
            with tarfile.open(args.out / "run.tar.gz") as archive:
                archive.extractall(args.out, filter="data")
            result = dict(exit=0, stdout="FETCHED", stderr="")
        (args.out / (args.action + ".json")).write_text(
            json.dumps(result, indent=2), encoding="utf-8"
        )
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
