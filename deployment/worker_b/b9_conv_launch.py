import subprocess
from pathlib import Path

base=Path('/home/wangxiaoyu/rua/worker_b9')
script=base/'b9_conv_download.py'
assert script.exists()
command=(f'timeout --kill-after=10s 190 /mnt/conda/wangxiaoyu/rua/coder-env/bin/python '
         f'-u {script} > {base}/conv_download.log 2>&1')
subprocess.run(['tmux','new-session','-d','-s','rua-B9-conv-download',command],check=True)
print('B9_CONV_DOWNLOAD_STARTED',flush=True)
