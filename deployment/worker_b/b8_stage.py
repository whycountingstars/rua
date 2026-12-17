import argparse
import json
import shlex
from pathlib import Path

from b2_manage import ROOT, keepalive, node_connection

BASE='/home/wangxiaoyu/rua/worker_b8'


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--node',default='207')
    parser.add_argument('--package',type=Path,default=ROOT/'runs/B8_sim_package_20261204')
    parser.add_argument('--remote-dir',default=BASE+'/LIBERO-PRO')
    args=parser.parse_args()
    source=args.package
    assert args.remote_dir.startswith('/home/wangxiaoyu/rua/worker_b8/')
    parts=json.loads((source/'parts.json').read_text())
    with node_connection(args.node) as node:
        keepalive(node)
        node.exec_command(f'mkdir -p {BASE}/parts {args.remote_dir}')[1].channel.recv_exit_status()
        for item in parts:
            dest=BASE+'/parts/'+item['name']
            with node.open_sftp() as sftp:
                try:
                    offset=sftp.stat(dest).st_size
                except OSError:
                    offset=0
                assert offset<=item['size']
                if offset<item['size']:
                    with (source/item['name']).open('rb') as origin,sftp.open(dest,'ab') as target:
                        origin.seek(offset)
                        target.set_pipelined(True)
                        while block:=origin.read(65536):
                            target.write(block)
            script=(
                'import hashlib,tarfile;from pathlib import Path;'
                f'p=Path({dest!r});root=Path({args.remote_dir!r});'
                f'assert hashlib.sha256(p.read_bytes()).hexdigest()=={item["sha256"]!r};'
                'a=tarfile.open(p);'
                'assert all(m.isfile() and (root/m.name).resolve().is_relative_to(root) '
                'for m in a.getmembers());a.extractall(root,filter="data");print("B8_PART_SHA_OK")'
            )
            _,stdout,stderr=node.exec_command('python3 -c '+shlex.quote(script),timeout=60)
            output,error=stdout.read().decode(),stderr.read().decode()
            if stdout.channel.recv_exit_status():
                raise RuntimeError(error)
            print(item['name'],output.strip(),flush=True)
        if not (source/'files.json').exists():
            print('B8_ALL_PARTS_SHA_OK')
            return
        with node.open_sftp() as sftp:
            sftp.put(str(source/'files.json'),BASE+'/files.json')
        script=(
            'import json,hashlib;from pathlib import Path;'
            f'b=Path({BASE!r});items=json.loads((b/"files.json").read_text());'
            'assert all(hashlib.sha256((b/"LIBERO-PRO"/i["name"]).read_bytes()).hexdigest()'
            '==i["sha256"] for i in items);print("B8_ALL_FILES_SHA_OK",len(items))'
        )
        _,stdout,stderr=node.exec_command('python3 -c '+shlex.quote(script),timeout=90)
        print(stdout.read().decode())
        if stdout.channel.recv_exit_status():
            raise RuntimeError(stderr.read().decode())


if __name__=='__main__':
    main()
