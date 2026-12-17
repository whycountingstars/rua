from pathlib import Path

base=Path('/home/wangxiaoyu/rua/worker_b9')
for name in ['conv_download.log','conv_download_result.json']:
    path=base/name
    if path.exists():
        print(name,path.read_text()[-3500:],flush=True)
