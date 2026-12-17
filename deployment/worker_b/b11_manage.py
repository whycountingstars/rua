import argparse
import base64
import hashlib
import io
import shlex
import tarfile
from pathlib import Path

from b2_manage import ROOT, keepalive, node_connection, stream_command

BASE='/home/wangxiaoyu/rua/worker_b11'
PYTHON='/mnt/conda/wangxiaoyu/rua/coder-env/bin/python'


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['stage','plan','start','status','fetch','artifact'])
    parser.add_argument('--node',default='200')
    parser.add_argument('--pci',default='1A')
    parser.add_argument('--job',default='B11_unused')
    parser.add_argument('--mode',choices=['train','eval','merge'],default='train')
    parser.add_argument('--data',type=Path)
    parser.add_argument('--plan',type=Path)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--adapter-job')
    parser.add_argument('--seq',type=int,default=256,choices=[256,192])
    args=parser.parse_args()
    assert args.job.startswith('B11_') and args.job.replace('_','').isalnum()
    assert len(args.pci)==2 and all(c in '0123456789abcdefABCDEF' for c in args.pci)
    run=BASE+'/'+args.job
    with node_connection(args.node) as node:
        keepalive(node)
        if args.action in ['stage','plan']:
            stream_command(node,'mkdir -p '+BASE+'/data')
            paths=[]
            if args.action=='stage':
                paths=[(ROOT/'deployment/worker_b'/n,BASE+'/'+n) for n in [
                    'b11_train.py','b11_eval.py','b11_merge.py','b11_merge_math.py',
                    'b11_adapters.py','b11_batch.py',
                    'b3_latency.py','b4_cuda.py']]
                if args.data:
                    for name in ['train.jsonl','validation.jsonl','plan.json']:
                        paths.append((args.data/name,BASE+'/data/'+name))
            if args.plan:
                paths.append((args.plan,BASE+'/'+args.plan.name))
            with node.open_sftp() as sftp:
                for path,dest in paths:
                    sftp.put(str(path),dest)
                    code=('from pathlib import Path;import hashlib;assert hashlib.sha256('
                          f'Path({dest!r}).read_bytes()).hexdigest()=='
                          f'{hashlib.sha256(path.read_bytes()).hexdigest()!r};print("B11_SHA_OK")')
                    if stream_command(node,'python3 -c '+shlex.quote(code)):
                        raise RuntimeError('Stage SHA failed')
            return
        if args.action=='start':
            if args.mode=='train':
                script=(f'{BASE}/b11_train.py --data {BASE}/data --seq {args.seq} '
                        '--prior /home/wangxiaoyu/rua/worker_b10/'
                        'B10_train_20261204_r1/output/adapter_final.pt')
            else:
                assert args.plan
                runner='b11_merge.py' if args.mode=='merge' else 'b11_eval.py'
                script=f'{BASE}/{runner} --plan {BASE}/{args.plan.name}'
                if args.adapter_job:
                    assert args.adapter_job.startswith('B11_')
                    assert args.adapter_job.replace('_','').isalnum()
                    script+=f' --adapter {BASE}/{args.adapter_job}/output/adapter_final.pt'
            command=(f'env CUDA_VISIBLE_DEVICES=__INDEX__ OMP_NUM_THREADS=4 '
                     'OPENBLAS_NUM_THREADS=4 MKL_NUM_THREADS=4 '
                     f'timeout --signal=TERM --kill-after=15s 3600 {PYTHON} -u {script} '
                     f'--out {run}/output --pci {args.pci} > {run}/console.log 2>&1')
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
print('B11_JOB_STARTED',row)
'''
            return stream_command(node,'python3 -',code)
        if args.action=='status':
            code=('from pathlib import Path;'
                  f'r=Path({run!r});p=r/"console.log";'
                  'print("\\n".join(p.read_text().splitlines()[-6:]));'
                  'p=r/"output/complete.json";print(p.read_text() if p.exists() else "")')
            return stream_command(node,'python3 -c '+shlex.quote(code))
        if args.action=='artifact':
            assert args.out
            args.out.mkdir(exist_ok=True)
            path=args.out/'adapter_final.pt'
            dest=run+'/output/adapter_final.pt'
            with node.open_sftp() as sftp:
                size=sftp.stat(dest).st_size
                offset=path.stat().st_size if path.exists() else 0
                assert offset<=size
                with sftp.open(dest,'rb') as source,path.open('ab') as target:
                    source.seek(offset)
                    report_at=offset
                    while block:=source.read(65536):
                        target.write(block)
                        offset+=len(block)
                        if offset-report_at>=1024**2:
                            print('B11_ADAPTER_BYTES',offset,'/',size,flush=True)
                            report_at=offset
            assert path.stat().st_size==size
            digest=hashlib.sha256(path.read_bytes()).hexdigest()
            code=('from pathlib import Path;import hashlib;assert hashlib.sha256('
                  f'Path({dest!r}).read_bytes()).hexdigest()=={digest!r};'
                  'print("B11_ADAPTER_SHA_OK")')
            return stream_command(node,'python3 -c '+shlex.quote(code))
        assert args.out and not args.out.exists()
        code=('import tarfile,base64,io;from pathlib import Path;'
              f'r=Path({run!r});b=io.BytesIO();a=tarfile.open(fileobj=b,mode="w:gz");'
              '[a.add(p,arcname=p.name) for p in (r/"output").iterdir() '
              'if p.is_file() and p.suffix!=".pt"];'
              '[a.add(r/n,arcname=n) for n in ["console.log","gpu_selection.json"]];'
              'a.close();print(base64.b64encode(b.getvalue()).decode())')
        _,stdout,stderr=node.exec_command('python3 -c '+shlex.quote(code),timeout=120)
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
        print('B11_FETCHED',args.out)


if __name__=='__main__':
    main()
