import argparse
import base64
import hashlib
import io
import shlex
import tarfile
from pathlib import Path

from b2_manage import ROOT, keepalive, node_connection, stream_command

BASE='/home/wangxiaoyu/rua/worker_b8'
SIM_DEPS=BASE+'/sim_deps'


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['stage','start','status','fetch'])
    parser.add_argument('--node',default='207')
    parser.add_argument('--pci',default='04')
    parser.add_argument('--mode',choices=['sim','semantic'],required=True)
    parser.add_argument('--job',required=True)
    parser.add_argument('--out',type=Path)
    args=parser.parse_args()
    assert args.job.startswith('B8_') and args.job.replace('_','').isalnum()
    assert len(args.pci)==2 and all(c in '0123456789ABCDEFabcdef' for c in args.pci)
    run=BASE+'/'+args.job
    with node_connection(args.node) as node:
        keepalive(node)
        if args.action=='stage':
            stream_command(node,'mkdir -p '+BASE)
            paths=[ROOT/'deployment/worker_b'/name for name in [
                'b8_sim.py','b8_semantic_run.py','b3_latency.py','b4_cuda.py']]
            if args.mode=='semantic':
                paths.append(ROOT/'runs/B8_semantic_plan_20261204/plan.json')
            with node.open_sftp() as sftp:
                for path in paths:
                    sftp.put(str(path),BASE+'/'+path.name)
                    code=('from pathlib import Path;import hashlib;assert hashlib.sha256('
                          f'Path({BASE+"/"+path.name!r}).read_bytes()).hexdigest()=='
                          f'{hashlib.sha256(path.read_bytes()).hexdigest()!r};print("B8_SHA_OK")')
                    if stream_command(node,'python3 -c '+shlex.quote(code)):
                        raise RuntimeError('Stage SHA failed')
            return
        if args.action=='start':
            if args.mode=='sim':
                python='/mnt/conda/wangxiaoyu/rua/env/bin/python'
                environment=(f'PYTHONPATH={SIM_DEPS} MUJOCO_GL=egl PYOPENGL_PLATFORM=egl '
                             'MUJOCO_EGL_DEVICE_ID=__INDEX__ ROBOSUITE_EGL_DEVICE_ID=__INDEX__ ')
                script=f'{BASE}/b8_sim.py --out {run}/output --pci {args.pci}'
            else:
                python='/mnt/conda/wangxiaoyu/rua/coder-env/bin/python'
                environment=''
                script=(f'{BASE}/b8_semantic_run.py --out {run}/output --pci {args.pci} '
                        f'--plan {BASE}/plan.json')
            command=(f'env CUDA_VISIBLE_DEVICES=__INDEX__ {environment}'
                     'OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 MKL_NUM_THREADS=4 '
                     f'timeout --signal=TERM --kill-after=15s 1800 {python} -u {script} '
                     f'> {run}/console.log 2>&1')
            code=f"""import subprocess,json
from pathlib import Path
run=Path({run!r});assert not run.exists(),'Output exists'
raw=subprocess.check_output(['nvidia-smi','--query-gpu=index,pci.bus_id,memory.used','--format=csv,noheader,nounits'],text=True)
rows=[r.split(',') for r in raw.splitlines()]
available=[r for r in rows
 if r[1].strip().split(':')[1].lower()=={args.pci.lower()!r} and int(r[2])<128]
assert len(available)==1,'Requested GPU not idle'
row=available[0];run.mkdir()
(run/'gpu_selection.json').write_text(json.dumps(dict(index=row[0].strip(),pci=row[1].strip(),used_mib=int(row[2]))))
command={command!r}.replace('__INDEX__',row[0].strip())
subprocess.run(['tmux','new-session','-d','-s','rua-{args.job}',command],check=True)
print('B8_JOB_STARTED',row)
"""
            return stream_command(node,'python3 -',code)
        if args.action=='status':
            return stream_command(
                node,f'tail -n 7 {run}/console.log; '
                f'test ! -f {run}/output/complete.json || cat {run}/output/complete.json')
        assert args.out and not args.out.exists()
        code=(
            'import tarfile,base64,io;from pathlib import Path;'
            f'r=Path({run!r});b=io.BytesIO();a=tarfile.open(fileobj=b,mode="w:gz");'
            '[a.add(p,arcname=p.name) for p in (r/"output").iterdir() if p.is_file()];'
            '[a.add(r/n,arcname=n) for n in ["console.log","gpu_selection.json"]];a.close();'
            'print(base64.b64encode(b.getvalue()).decode())'
        )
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
        print('B8_FETCHED',args.out)


if __name__=='__main__':
    main()
