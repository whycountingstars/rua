set -eu
timeout 20 python3 -u - <<'PY'
import hashlib,json,pathlib,shlex,subprocess
base=pathlib.Path('/home/wangxiaoyu/rua/part_a_20261209')
python='/mnt/conda/wangxiaoyu/rua/coder-env/bin/python'
assert hashlib.sha256((base/'part_train.py').read_bytes()).hexdigest()=='d5469cb3456329784c0a5ddb6e216daccd3adabe7109ae5483351d5b734f8c6d'
rows=subprocess.check_output(['nvidia-smi','--query-gpu=uuid,memory.used','--format=csv,noheader,nounits'],text=True,timeout=12)
available=[line.split(',')[0].strip() for line in rows.splitlines() if int(line.split(',')[1])<128]
assert available,'No free GPU'
gpu=available[0]
commands=[]
for name,dataset,checkpoint in [
 ('bbox40',base/'data_bbox',base/'yolo11s.pt'),
 ('seg40',base/'data_seg',pathlib.Path('/home/wangxiaoyu/rua/reliability_a/yolo11s-seg.pt'))]:
 assert dataset.is_dir() and checkpoint.is_file() and not (base/name).exists()
 command=['env',f'CUDA_VISIBLE_DEVICES={gpu}',
  'PYTHONPATH=/home/wangxiaoyu/rua/reliability_a/deps',f'YOLO_CONFIG_DIR={base}/settings',
  'OMP_NUM_THREADS=4','OPENBLAS_NUM_THREADS=4','MKL_NUM_THREADS=4',
  'timeout','--kill-after=20','2400',python,'-u',str(base/'part_train.py'),
  '--data',str(dataset),'--out',str(base/name),'--weights',str(checkpoint),
  '--epochs','40','--batch','16']
 commands.append(shlex.join(command)+' > '+shlex.quote(str(base/(name+'.log')))+' 2>&1')
 (base/(name+'_launch.json')).write_text(json.dumps({'gpu_uuid':gpu,'command':command,'session':'rua-part-serial40'},indent=2))
script=base/'serial40.sh'
script.write_text('set -eu\n'+'\n'.join(commands)+'\necho PART_SERIAL_COMPLETE\n')
subprocess.run(['tmux','new-session','-d','-s','rua-part-serial40','bash',str(script)],check=True)
print(json.dumps({'started':'rua-part-serial40','gpu':gpu,'jobs':['bbox40','seg40']}),flush=True)
PY
