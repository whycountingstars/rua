import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def remote():
    sys.path.insert(0, str(ROOT.parent / "远程算力"))
    from remote_207 import node_connection

    script = """
import json,pathlib,subprocess,importlib.util,os
print(subprocess.run(['nvidia-smi','--query-gpu=index,pci.bus_id,memory.used,memory.total','--format=csv'],capture_output=True,text=True,timeout=15).stdout)
print(subprocess.run(['nvidia-smi','--query-compute-apps=pid,process_name,used_gpu_memory','--format=csv'],capture_output=True,text=True,timeout=15).stdout)
print(subprocess.run(['tmux','list-sessions'],capture_output=True,text=True,timeout=10).stdout)
packages=['ultralytics','torch','torchvision','transformers','cv2','requests','safetensors']
print(json.dumps({'packages':{k:importlib.util.find_spec(k) is not None for k in packages}}))
for root in ['/home/wangxiaoyu/rua/checkpoints','/home/wangxiaoyu/rua','/mnt/conda/wangxiaoyu']:
 print(json.dumps({'directory':root,'names':[p.name for p in pathlib.Path(root).iterdir()]}))
print(json.dumps({'proxy_environment_names':[k for k in os.environ if 'proxy' in k.lower()]}))
"""
    with node_connection("207") as node:
        from reliability_remote import execute

        result = execute(
            node,
            "timeout 65 /mnt/conda/wangxiaoyu/rua/coder-env/bin/python -u -",
            script,
            seconds=75,
        )
    return result


def network():
    import requests

    urls = [
        "https://huggingface.co/api/models/IDEA-Research/grounding-dino-tiny",
        "https://huggingface.co/api/models/Ultralytics/YOLO11",
        "https://raw.githubusercontent.com/ultralytics/ultralytics/main/ultralytics/cfg/models/11/yolo11-seg.yaml",
    ]
    results = []
    for url in urls:
        try:
            response = requests.get(url, timeout=25)
            value = dict(url=url, status=response.status_code, length=len(response.content))
            if "api/models" in url and response.ok:
                data = response.json()
                value.update(
                    revision=data.get("sha"),
                    files=[x["rfilename"] for x in data.get("siblings", [])],
                )
            results.append(value)
        except requests.RequestException as exc:
            results.append(dict(url=url, error=type(exc).__name__))
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = {
            name: pool.submit(function)
            for name, function in [("remote", remote), ("network", network)]
        }
        for name, future in pending.items():
            try:
                result = future.result()
            except Exception as exc:
                result = dict(error=f"{type(exc).__name__}: {exc}")
            (args.out / f"{name}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
            print(name, json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
