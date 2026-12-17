import argparse
import json
from pathlib import Path

from b2_manage import keepalive, node_connection


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--node',default='204')
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    assert not args.out.exists()
    code="""import importlib.util,json,subprocess,os
from pathlib import Path
commands=[['nvidia-smi','--query-gpu=index,pci.bus_id,name,memory.used,memory.total',
 '--format=csv'],['nvidia-smi','--query-compute-apps=pid,process_name,used_gpu_memory',
 '--format=csv']]
for argv in commands:
 p=subprocess.run(argv,capture_output=True,text=True,timeout=15)
 print(json.dumps(dict(argv=argv,stdout=p.stdout,stderr=p.stderr,exit=p.returncode)),flush=True)
for root in ['/home/wangxiaoyu/rua','/home/wangxiaoyu/vla','/mnt/conda/wangxiaoyu/rua']:
 p=Path(root)
 names=[q.name for q in p.iterdir()] if p.exists() else []
 print(json.dumps(dict(directory=root,names=names)),flush=True)
names=['mujoco','robosuite','libero','liberopro','OpenGL','glfw','torch','transformers']
for name in names:
 try:
  s=importlib.util.find_spec(name)
  print(json.dumps(dict(module=name,origin=None if s is None else s.origin)),flush=True)
 except ModuleNotFoundError:
  print(json.dumps(dict(module=name,error='parent module unavailable')),flush=True)
paths=['/home/wangxiaoyu/vla/LIBERO','/home/wangxiaoyu/vla/libero',
 '/home/wangxiaoyu/rua/LIBERO-PRO','/home/wangxiaoyu/rua/libero',
 '/usr/lib/x86_64-linux-gnu/libEGL.so.1']
for path in paths:
 print(json.dumps(dict(path=path,exists=Path(path).exists())),flush=True)
"""
    with node_connection(args.node) as node:
        keepalive(node)
        stdin,stdout,stderr=node.exec_command(
            'timeout 60 /mnt/conda/wangxiaoyu/rua/env/bin/python -u -',timeout=70)
        stdin.write(code)
        stdin.channel.shutdown_write()
        output,error=stdout.read().decode(),stderr.read().decode()
        result=dict(node=args.node,exit_code=stdout.channel.recv_exit_status(),
                    output=output,error=error)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,indent=2))
    print(output)
    if error:
        print(error)


if __name__=='__main__':
    main()
