set -eu
PART_BASE=/home/wangxiaoyu/rua/part_a_20261209
PART_PY=/mnt/conda/wangxiaoyu/rua/coder-env/bin/python
PART_DEPS=/home/wangxiaoyu/rua/reliability_a/deps
export PART_BASE PART_PY PART_DEPS
python3 - <<'PY'
import hashlib,json,os,pathlib,subprocess,tarfile
base=pathlib.Path(os.environ['PART_BASE'])
import shutil
font=pathlib.Path(os.environ['PART_DEPS'])/'matplotlib/mpl-data/fonts/ttf/DejaVuSans.ttf'
if font.exists():
 (base/'settings/Ultralytics').mkdir(parents=True,exist_ok=True)
 shutil.copyfile(font,base/'settings/Ultralytics/Arial.ttf')
archive=base/'paco_parts.tar.gz'
assert hashlib.sha256(archive.read_bytes()).hexdigest()=='9cb674707e8d265651f96ecfce18b36761af1d28cbc060882f0673d07109590c'
data=base/'data_bbox'
data.mkdir(exist_ok=False)
with tarfile.open(archive) as handle:
 for member in handle.getmembers():
  assert member.isfile() and (data/member.name).resolve().is_relative_to(data)
 handle.extractall(data,filter='data')
seg=base/'data_seg'
seg.mkdir(exist_ok=False)
for path in data.iterdir():
 if path.name!='labels':(seg/path.name).symlink_to(path)
labels=base/'seg_labels.tar.gz'
assert hashlib.sha256(labels.read_bytes()).hexdigest()=='b702616c11157149a98ff07fbcd599badde78b9896473f478209734a5437a290'
with tarfile.open(labels) as handle:
 for member in handle.getmembers():
  assert member.isfile() and (seg/member.name).resolve().is_relative_to(seg)
 handle.extractall(seg,filter='data')
weights=base/'yolo11s.pt'
assert hashlib.sha256(weights.read_bytes()).hexdigest()=='85a76fe86dd8afe384648546b56a7a78580c7cb7b404fc595f97969322d502d5'
rows=subprocess.check_output(['nvidia-smi','--query-gpu=uuid,memory.used','--format=csv,noheader,nounits'],text=True,timeout=12)
available=[line.split(',')[0].strip() for line in rows.splitlines() if int(line.split(',')[1])<128]
assert len(available)>=2,'Two free GPUs required for the fixed paired training jobs'
for name,gpu,dataset,checkpoint in [
 ('bbox40',available[0],data,weights),
 ('seg40',available[1],seg,pathlib.Path('/home/wangxiaoyu/rua/reliability_a/yolo11s-seg.pt'))]:
 command=['env',f'CUDA_VISIBLE_DEVICES={gpu}',f'PYTHONPATH={os.environ["PART_DEPS"]}',
  f'YOLO_CONFIG_DIR={base}/settings','OMP_NUM_THREADS=4','OPENBLAS_NUM_THREADS=4',
  'MKL_NUM_THREADS=4','timeout','--kill-after=20','2400',os.environ['PART_PY'],'-u',
  str(base/'part_train.py'),'--data',str(dataset),'--out',str(base/name),
  '--weights',str(checkpoint),'--epochs','40','--batch','16']
 import shlex
 shell=shlex.join(command)+' > '+shlex.quote(str(base/(name+'.log')))+' 2>&1'
 subprocess.run(['tmux','new-session','-d','-s','rua-part-'+name,'bash','-c',shell],check=True)
 (base/(name+'_launch.json')).write_text(json.dumps({'gpu_uuid':gpu,'command':command,'session':'rua-part-'+name},indent=2))
 print(json.dumps({'started':name,'gpu':gpu}),flush=True)
PY
