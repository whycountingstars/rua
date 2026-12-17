import argparse
import json
import shlex
from pathlib import Path

from b2_manage import keepalive, node_connection

BASE='/home/wangxiaoyu/rua/worker_b8'
RUNTIME='/mnt/conda/wangxiaoyu/rua/B8_sim'


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['setup','status','script','upload'])
    parser.add_argument('--node',default='207')
    parser.add_argument('--script',type=Path)
    parser.add_argument('--out',type=Path)
    args=parser.parse_args()
    with node_connection(args.node) as node:
        keepalive(node)
        if args.action=='upload':
            assert args.script and args.script.is_file()
            node.exec_command('mkdir -p '+BASE)[1].channel.recv_exit_status()
            with node.open_sftp() as sftp:
                sftp.put(str(args.script),BASE+'/'+args.script.name)
            print('B8_UPLOADED',args.script.name)
            return
        if args.action=='setup':
            command=(f'. /usr/local/bin/SCI_NET on >/dev/null; '
                     f'mkdir -p {RUNTIME}/deps {RUNTIME}/cache; '
                     f'/mnt/conda/wangxiaoyu/rua/env/bin/python -m pip install '
                     f'--target {RUNTIME}/deps --cache-dir {RUNTIME}/cache '
                     '--index-url https://pypi.org/simple '
                     "'numpy==1.26.4' 'mujoco==3.3.0' 'robosuite==1.5.2' "
                     "'bddl' 'gym==0.26.2' 'easydict' 'PyOpenGL' 'glfw' 'imageio' 'h5py' "
                     "'opencv-python-headless<4.12' 'numba==0.61.2' 'termcolor' 'lxml' "
                     f'> {BASE}/setup.log 2>&1')
            node.exec_command('mkdir -p '+BASE)[1].channel.recv_exit_status()
            bounded='timeout --kill-after=10 600 bash -c '+shlex.quote(command)
            code=("import subprocess;subprocess.run(['tmux','new-session','-d','-s',"
                  f"'rua-B8-setup-20261204',{bounded!r}],check=True)")
            command='python3 -c '+shlex.quote(code)
        elif args.action=='status':
            command=f'tail -n 9 {BASE}/setup.log'
        else:
            assert args.script
            command='timeout 75 /mnt/conda/wangxiaoyu/rua/env/bin/python -u -'
        stdin,stdout,stderr=node.exec_command(command,timeout=85)
        if args.action=='script':
            stdin.write(args.script.read_text(encoding='utf-8'))
        stdin.channel.shutdown_write()
        output,error=stdout.read().decode(),stderr.read().decode()
        value=dict(output=output,error=error,exit=stdout.channel.recv_exit_status())
        if args.out:
            assert not args.out.exists()
            args.out.parent.mkdir(exist_ok=True,parents=True)
            args.out.write_text(json.dumps(value,indent=2))
        print(output)
        if error:
            print(error)


if __name__=='__main__':
    main()
