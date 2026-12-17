import argparse
import hashlib
import json
import shlex
import sys
import time
from pathlib import Path

ROOT = Path(__file__).absolute().parents[2]
sys.path.insert(0, str(next(p for p in ROOT.parent.iterdir() if (p / "remote_vla.py").is_file())))
from remote_207 import node_connection  # noqa: E402

BASE = "/home/wangxiaoyu/rua/part_a_20261209"
PYTHON = "/mnt/conda/wangxiaoyu/rua/coder-env/bin/python"


def execute(node, command, *, script=None, seconds=45, echo=True):
    stdin, stdout, stderr = node.exec_command(command, timeout=seconds)
    if script is not None:
        stdin.write(script)
        stdin.flush()
    stdin.channel.shutdown_write()
    channel, chunks = stdout.channel, []
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        for ready, receive in (
            (channel.recv_ready, channel.recv),
            (channel.recv_stderr_ready, channel.recv_stderr),
        ):
            if ready():
                block = receive(65536).decode(errors="replace")
                chunks.append(block)
                if echo:
                    print(block, end="", flush=True)
        if (
            channel.exit_status_ready()
            and not channel.recv_ready()
            and not channel.recv_stderr_ready()
        ):
            return {"exit_code": channel.recv_exit_status(), "output": "".join(chunks)}
        time.sleep(0.05)
    channel.close()
    return {"exit_code": None, "output": "".join(chunks), "error": "channel_deadline"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=["probe", "script", "upload", "stream-upload", "stream-download", "download"],
    )
    parser.add_argument("--node", default="207", choices=["200", "204", "207"])
    parser.add_argument("--file", type=Path)
    parser.add_argument("--remote")
    parser.add_argument("--seconds", type=int, default=45)
    args = parser.parse_args()
    out = ROOT / "runs/A_part_deploy_20261209_v1"
    out.mkdir(exist_ok=True)
    with node_connection(args.node) as node:
        if args.action == "probe":
            code = """
import importlib.util,json,pathlib,subprocess
for command in [
['nvidia-smi','--query-gpu=index,name,pci.bus_id,uuid,memory.used,memory.total','--format=csv'],
['nvidia-smi','--query-compute-apps=gpu_uuid,pid,process_name,used_gpu_memory','--format=csv'],
['bash','-lc','command -v nvcc; ls -d /usr/local/cuda* /mnt/conda/wangxiaoyu/rua/*; '
 'df -h /home/wangxiaoyu /mnt/conda/wangxiaoyu'],
['tmux','list-sessions']]:
 try:
  result=subprocess.run(command,capture_output=True,text=True,timeout=12)
  print(json.dumps({'command':command,'exit_code':result.returncode,
   'stdout':result.stdout,'stderr':result.stderr}),flush=True)
 except Exception as exc:print(json.dumps({'command':command,'error':str(exc)}),flush=True)
packages=['torch','torchvision','detectron2','ultralytics','cv2','transformers','gdown',
 'timm','ftfy','fairscale','yacs','fvcore','omegaconf']
print(json.dumps({'packages':{name:importlib.util.find_spec(name) is not None
 for name in packages}}),flush=True)
import torch
print(json.dumps({'torch':torch.__version__,'cuda_runtime':torch.version.cuda}),flush=True)
"""
            result = execute(node, "timeout 40 " + PYTHON + " -u -", script=code, seconds=50)
        elif args.action == "script":
            if args.file is None:
                parser.error("--file is required")
            result = execute(
                node, "bash -s", script=args.file.read_text(encoding="utf-8"), seconds=args.seconds
            )
        else:
            if args.file is None or not args.remote or not args.remote.startswith(BASE + "/"):
                parser.error("--file and a remote path inside this task's directory are required")
            if args.action == "stream-upload":
                parent = args.remote.rsplit("/", 1)[0]
                checked = execute(node, "mkdir -p " + shlex.quote(parent))
                if checked["exit_code"] != 0:
                    raise RuntimeError("Remote directory creation failed")
                temporary = args.remote + ".uploading"
                channel = node.get_transport().open_session(timeout=args.seconds)
                channel.settimeout(args.seconds)
                channel.exec_command("cat > " + shlex.quote(temporary))
                sent, started = 0, time.monotonic()
                with args.file.open("rb") as handle:
                    while block := handle.read(1024 * 1024):
                        channel.sendall(block)
                        sent += len(block)
                        if sent % (4 * 1024 * 1024) == 0:
                            print(
                                json.dumps(
                                    {
                                        "uploaded_bytes": sent,
                                        "elapsed_s": time.monotonic() - started,
                                    }
                                ),
                                flush=True,
                            )
                channel.shutdown_write()
                code = channel.recv_exit_status()
                channel.close()
                if code != 0:
                    raise RuntimeError("Streaming upload failed")
                digest = hashlib.sha256(args.file.read_bytes()).hexdigest()
                verify = "import hashlib,pathlib; p=pathlib.Path(" + repr(temporary) + "); "
                verify += "assert hashlib.sha256(p.read_bytes()).hexdigest()==" + repr(digest)
                verify += "; p.replace(" + repr(args.remote) + "); print('UPLOAD_SHA_VERIFIED')"
                checked = execute(node, "python3 -c " + shlex.quote(verify), seconds=45)
                if checked["exit_code"] != 0:
                    raise RuntimeError("Streaming upload digest mismatch")
                result = {
                    "status": "uploaded_verified",
                    "remote": args.remote,
                    "bytes": sent,
                    "sha256": digest,
                    "elapsed_s": time.monotonic() - started,
                }
                (out / f"upload_{args.node}_{time.time_ns()}.json").write_text(
                    json.dumps(result, indent=2), encoding="utf-8"
                )
                return
            if args.action == "stream-download":
                import base64

                verify_code = (
                    "import pathlib,hashlib,json,base64; p=pathlib.Path("
                    + repr(args.remote)
                    + "); raw=p.read_bytes(); print(json.dumps({'bytes':len(raw),"
                    + "'sha256':hashlib.sha256(raw).hexdigest(),"
                    + "'data':base64.b64encode(raw).decode()}))"
                )
                checked = execute(
                    node, "python3 -c " + shlex.quote(verify_code), seconds=args.seconds, echo=False
                )
                if checked["exit_code"] != 0:
                    raise RuntimeError("Cannot verify remote download source")
                metadata = json.loads(checked["output"])
                raw = base64.b64decode(metadata.pop("data"), validate=True)
                if len(raw) != metadata["bytes"]:
                    raise RuntimeError("Streaming download did not complete")
                if hashlib.sha256(raw).hexdigest() != metadata["sha256"]:
                    raise RuntimeError("Streaming download digest mismatch")
                args.file.parent.mkdir(parents=True, exist_ok=True)
                temporary = args.file.with_suffix(args.file.suffix + ".downloading")
                temporary.write_bytes(raw)
                temporary.replace(args.file)
                result = {"status": "downloaded_verified", "remote": args.remote, **metadata}
                (out / f"download_{args.node}_{time.time_ns()}.json").write_text(
                    json.dumps(result, indent=2), encoding="utf-8"
                )
                print("DOWNLOAD_SHA_VERIFIED", flush=True)
                return
            with node.open_sftp() as sftp:
                sftp.get_channel().settimeout(args.seconds)
                if args.action == "upload":
                    parent = str(Path(args.remote).parent).replace("\\", "/")
                    checked = execute(node, "mkdir -p " + shlex.quote(parent))
                    if checked["exit_code"] != 0:
                        raise RuntimeError("Remote directory creation failed")
                    sftp.put(str(args.file), args.remote)
                else:
                    args.file.parent.mkdir(parents=True, exist_ok=True)
                    sftp.get(args.remote, str(args.file))
            result = {
                "status": args.action + "_completed",
                "remote": args.remote,
                "bytes": args.file.stat().st_size,
            }
    (out / f"{args.action}_{args.node}_{time.time_ns()}.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    if result.get("exit_code", 0) != 0:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
