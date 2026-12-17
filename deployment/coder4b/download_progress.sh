set -eu
python3 - <<'PY'
import json,re
from pathlib import Path
root=Path('/mnt/conda/wangxiaoyu/rua/cache/coder4b_parts_v2')
size=9078627624
chunk=(size+7)//8
effective=0
for i in range(8):
 p=root/f'model.safetensors.part{i:02}'
 have=p.stat().st_size if p.exists() else 0
 transfer=Path(str(p)+'.transfer'); headers=Path(str(p)+'.headers')
 extra=0
 if transfer.exists() and headers.exists():
  ranges=re.findall(r'content-range:\s*bytes\s+(\d+)-(\d+)/(\d+)',headers.read_text().lower())
  if ranges:
   start,end,total=map(int,ranges[-1])
   if start==i*chunk+have and total==size and transfer.stat().st_size<=end-start+1:
    extra=transfer.stat().st_size
 effective+=have+extra
 print('PART',i,have,extra)
print('EFFECTIVE_BYTES',effective,'PERCENT',round(100*effective/size,1))
print('COMPLETE',Path('/home/wangxiaoyu/rua/logs/coder_download_complete.json').exists())
PY
tail -n 8 /home/wangxiaoyu/rua/logs/coder_download.log
