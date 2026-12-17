import argparse
import base64
import hashlib
import io
import shlex
import tarfile
from pathlib import Path

from b2_manage import ROOT, keepalive, node_connection, stream_command

BASE='/home/wangxiaoyu/rua/worker_b9'
PYTHON='/mnt/conda/wangxiaoyu/rua/coder-env/bin/python'
DEPS=BASE+'/fla032_deps'


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['stage','plan','upload','deps','script','start','status','fetch'])
    parser.add_argument('--node',default='207')
    parser.add_argument('--pci',default='04')
    parser.add_argument('--job',default='B9_unused')
    parser.add_argument('--plan',type=Path)
    parser.add_argument('--script',type=Path)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--backend',choices=['original','fla'],default='original')
    parser.add_argument('--model',choices=['coder','base'],default='coder')
    parser.add_argument('--limit',type=int)
    parser.add_argument('--noninstrument',action='store_true')
    args=parser.parse_args()
    assert args.job.startswith('B9_') and args.job.replace('_','').isalnum()
    assert len(args.pci)==2 and all(c in '0123456789abcdefABCDEF' for c in args.pci)
    run=BASE+'/'+args.job
    with node_connection(args.node) as node:
        keepalive(node)
        if args.action in ['stage','plan','upload','deps']:
            stream_command(node,'mkdir -p '+BASE)
            if args.action=='upload':
                assert args.script
                paths=[args.script]
            elif args.action=='plan':
                assert args.plan
                paths=[args.plan]
            elif args.action=='stage':
                paths=[ROOT/'deployment/worker_b'/n for n in [
                    'b9_run.py','b3_latency.py','b4_cuda.py']]
                if args.plan:
                    paths.append(args.plan)
            else:
                paths=list((ROOT/'runs/B9_kernel032_wheels_20261204').glob('*.whl'))
            with node.open_sftp() as sftp:
                for path in paths:
                    dest=BASE+'/'+path.name
                    sftp.put(str(path),dest)
                    code=('from pathlib import Path;import hashlib;assert hashlib.sha256('
                          f'Path({dest!r}).read_bytes()).hexdigest()=='
                          f'{hashlib.sha256(path.read_bytes()).hexdigest()!r};print("B9_SHA_OK")')
                    if stream_command(node,'python3 -c '+shlex.quote(code)):
                        raise RuntimeError('Stage SHA failed')
            if args.action=='deps':
                wheels=' '.join(shlex.quote(BASE+'/'+p.name) for p in paths)
                command=f'{PYTHON} -m pip install --no-deps --no-index --target {DEPS} {wheels}'
                return stream_command(node,'timeout 90 '+command)
            return
        if args.action=='script':
            assert args.script and args.out and not args.out.exists()
            _,stdout,stderr=node.exec_command(f'timeout 100 {PYTHON} -u -',timeout=110)
            stdin=stdout.channel.makefile_stdin('w')
            stdin.write(args.script.read_text(encoding='utf-8'))
            stdin.channel.shutdown_write()
            import json

            result=dict(output=stdout.read().decode(),error=stderr.read().decode(),
                        exit=stdout.channel.recv_exit_status())
            args.out.parent.mkdir(parents=True,exist_ok=True)
            args.out.write_text(json.dumps(result,indent=2))
            print(json.dumps(result))
            return
        if args.action=='start':
            assert args.plan
            environment=(f'PYTHONPATH={DEPS} ' if args.backend=='fla' else '')
            optional=f' --limit {args.limit}' if args.limit else ''
            optional+=' --noninstrument' if args.noninstrument else ''
            command=(f'env CUDA_VISIBLE_DEVICES=__INDEX__ {environment}'
                     f'TRITON_CACHE_DIR={BASE}/triton_cache OMP_NUM_THREADS=4 '
                     'OPENBLAS_NUM_THREADS=4 MKL_NUM_THREADS=4 '
                     f'timeout --signal=TERM --kill-after=15s 1800 {PYTHON} -u '
                     f'{BASE}/b9_run.py --out {run}/output --pci {args.pci} '
                     f'--backend {args.backend} --model {args.model} '
                     f'--plan {BASE}/{args.plan.name}{optional} '
                     f'> {run}/console.log 2>&1')
            code=f'''import subprocess,json
from pathlib import Path
run=Path({run!r});assert not run.exists(),'Output exists'
raw=subprocess.check_output(['nvidia-smi','--query-gpu=index,pci.bus_id,memory.used',
 '--format=csv,noheader,nounits'],text=True)
rows=[r.split(',') for r in raw.splitlines()]
available=[r for r in rows if r[1].strip().split(':')[1].lower()=={args.pci.lower()!r}
 and int(r[2])<128]
assert len(available)==1,'Requested GPU not idle'
row=available[0];run.mkdir()
(run/'gpu_selection.json').write_text(json.dumps(dict(index=row[0].strip(),
 pci=row[1].strip(),used_mib=int(row[2]))))
command={command!r}.replace('__INDEX__',row[0].strip())
subprocess.run(['tmux','new-session','-d','-s','rua-{args.job}',command],check=True)
print('B9_JOB_STARTED',row)
'''
            return stream_command(node,'python3 -',code)
        if args.action=='status':
            return stream_command(node,f'tail -n 8 {run}/console.log; '
                                  f'test ! -f {run}/output/complete.json || '
                                  f'cat {run}/output/complete.json')
        assert args.out and not args.out.exists()
        code=('import tarfile,base64,io;from pathlib import Path;'
              f'r=Path({run!r});b=io.BytesIO();a=tarfile.open(fileobj=b,mode="w:gz");'
              '[a.add(p,arcname=p.name) for p in (r/"output").iterdir() if p.is_file()];'
              '[a.add(r/n,arcname=n) for n in ["console.log","gpu_selection.json"]];'
              'a.close();print(base64.b64encode(b.getvalue()).decode())')
        _,stdout,stderr=node.exec_command('python3 -c '+shlex.quote(code),timeout=60)
        raw,error=stdout.read(),stderr.read()
        if stdout.channel.recv_exit_status():
            raise RuntimeError(error.decode())
        content=base64.b64decode(raw)
        args.out.mkdir(exist_ok=False)
        (args.out/'archive.tar.gz').write_bytes(content)
        with tarfile.open(fileobj=io.BytesIO(content),mode='r:gz') as archive:
            for member in archive.getmembers():
                target=args.out/member.name
                assert member.isfile() and target.resolve().is_relative_to(args.out.resolve())
                target.write_bytes(archive.extractfile(member).read())
        print('B9_FETCHED',args.out)


if __name__=='__main__':
    main()
