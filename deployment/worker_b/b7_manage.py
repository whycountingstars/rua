import argparse
import hashlib
import shlex
import stat
from pathlib import Path

from b2_manage import ROOT, keepalive, node_connection, stream_command

BASE = '/home/wangxiaoyu/rua/worker_b7'
PYTHON = '/mnt/conda/wangxiaoyu/rua/env/bin/python'
JOB = 'B7_pi05_20261204_r1'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=[
        'probe','stage','start','status','fetch','stop','relay-start','relay-stop'
    ])
    parser.add_argument('--node', default='204')
    parser.add_argument('--pci', default='B2')
    parser.add_argument('--out', type=Path)
    parser.add_argument('--job', default=JOB)
    args = parser.parse_args()
    if len(args.pci) != 2 or any(c not in '0123456789ABCDEFabcdef' for c in args.pci):
        parser.error('Invalid PCI')
    if not args.job.startswith('B7_') or not args.job.replace('_','').isalnum():
        parser.error('Invalid job')
    run = BASE+'/'+args.job
    with node_connection(args.node) as node:
        keepalive(node)
        if args.action == 'probe':
            return stream_command(node,'bash -s',
                                  (ROOT/'deployment/worker_b/b7_probe.sh').read_text())
        if args.action == 'stage':
            stream_command(node,'mkdir -p '+BASE)
            with node.open_sftp() as sftp:
                for name in ['b7_serve.py','b4_cuda.py','b7_relay.py']:
                    source = ROOT/'deployment/worker_b'/name
                    sftp.put(str(source),BASE+'/'+name)
                    code = (
                        'from pathlib import Path;import hashlib;assert hashlib.sha256('
                        f'Path({BASE+"/"+name!r}).read_bytes()).hexdigest()=='
                        f'{hashlib.sha256(source.read_bytes()).hexdigest()!r}'
                    )
                    if stream_command(node,'python3 -c '+shlex.quote(code)):
                        raise RuntimeError('Stage hash mismatch')
            return
        if args.action == 'relay-start':
            command=(f'timeout --signal=TERM --kill-after=10s 7200 {PYTHON} -u '
                     f'{BASE}/b7_relay.py remote --log {run}/relay_requests.jsonl '
                     f'> {run}/relay_console.log 2>&1')
            code=f"""import subprocess,socket
s=socket.socket();s.bind(('127.0.0.1',18929));s.close()
subprocess.run(['tmux','new-session','-d','-s','rua-B7-relay-20261204',{command!r}],check=True)
print('B7_RELAY_START')
"""
            return stream_command(node,'python3 -',code)
        if args.action == 'relay-stop':
            code=f"""import os,signal
from pathlib import Path
for p in Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:a=(p/'cmdline').read_bytes().split(bytes([0]))
 except (PermissionError,FileNotFoundError):continue
 match={str(BASE+'/b7_relay.py').encode()!r} in a and b'remote' in a
 if match:
  os.kill(int(p.name),signal.SIGTERM)
  print('B7_RELAY_STOP',p.name)
"""
            return stream_command(node,'python3 -',code)
        if args.action == 'start':
            command = (
                'env CUDA_VISIBLE_DEVICES=__INDEX__ OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 '
                'MKL_NUM_THREADS=4 TOKENIZERS_PARALLELISM=false '
                'HF_HOME=/mnt/conda/wangxiaoyu/rua/cache/huggingface '
                f'timeout --signal=TERM --kill-after=20s 7200 {PYTHON} -u {BASE}/b7_serve.py '
                f'--out {run}/output --pci {args.pci} --port 18927 > {run}/console.log 2>&1'
            )
            code = f"""import subprocess,socket,json
from pathlib import Path
run=Path({run!r});assert not run.exists(),'Output exists'
rows=subprocess.check_output(['nvidia-smi','--query-gpu=index,pci.bus_id,uuid,memory.used','--format=csv,noheader,nounits'],text=True)
all_rows=[r.split(',') for r in rows.splitlines()]
available=[r for r in all_rows
 if r[1].strip().split(':')[1].lower()=={args.pci.lower()!r} and int(r[3])<128]
assert len(available)==1,'Expected PCI not idle/visible'
row=available[0]
sock=socket.socket();sock.bind(('127.0.0.1',18927));sock.close()
run.mkdir()
selection=dict(index=row[0].strip(),pci=row[1].strip(),uuid_reported=row[2].strip(),
 memory_before_mib=int(row[3]),binding='index plus runtime PCI; UUID not trusted')
(run/'gpu_selection.json').write_text(json.dumps(selection))
command={command!r}.replace('__INDEX__',row[0].strip())
subprocess.run(['tmux','new-session','-d','-s','rua-{args.job}',command],check=True)
print('B7_START',row)
"""
            return stream_command(node,'python3 -',code)
        if args.action == 'status':
            code = f"""import json,socket
from pathlib import Path
r=Path({run!r})
names=['gpu_selection.json','output/binding.json','output/integrity.json','output/ready.json']
for name in names:
 p=r/name
 if p.exists():print(name,p.read_text())
log=r/'console.log'
if log.exists():print('CONSOLE_TAIL','\\n'.join(log.read_text().splitlines()[-6:]))
"""
            return stream_command(node,'python3 -',code)
        if args.action == 'stop':
            code = f"""import json,os,signal
from pathlib import Path
run=Path({run!r});pid=json.loads((run/'output/binding.json').read_text())['pid']
argv=Path('/proc')/str(pid)/'cmdline'
if argv.exists():
 a=argv.read_bytes().split(bytes([0]))
 assert {str(BASE+'/b7_serve.py').encode()!r} in a
 assert {str(run+'/output').encode()!r} in a
 os.kill(pid,signal.SIGTERM);print('B7_SIGTERM',pid)
else:print('B7_ALREADY_EXITED')
"""
            return stream_command(node,'python3 -',code)
        if not args.out:
            parser.error('fetch requires --out')
        args.out.mkdir(exist_ok=False,parents=True)
        with node.open_sftp() as sftp:
            for folder in ['', '/output']:
                for item in sftp.listdir_attr(run+folder):
                    if not stat.S_ISREG(item.st_mode):
                        continue
                    with sftp.open(run+folder+'/'+item.filename,'rb') as source:
                        data=source.read()
                    (args.out/item.filename).write_bytes(data)
        print('B7_FETCHED',args.out)


if __name__ == '__main__':
    main()
