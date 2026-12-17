set -eu
python3 - <<'PY'
import os, signal
from pathlib import Path
for entry in Path('/proc').iterdir():
    if not entry.name.isdigit(): continue
    try:
        argv=(entry/'cmdline').read_bytes().split(b'\0')
        owned=entry.stat().st_uid==os.getuid()
        script=b'/home/wangxiaoyu/rua/parallel_checkpoint.py' in argv
        curl=argv and Path(os.fsdecode(argv[0])).name=='curl' and any(x.startswith(b'/mnt/conda/wangxiaoyu/rua/cache/checkpoint_parts/') for x in argv)
        if owned and (script or curl):
            os.kill(int(entry.name), signal.SIGTERM)
            print('STOPPED_TASK_DOWNLOADER', entry.name)
    except (FileNotFoundError, ProcessLookupError): pass
PY
for task_session in rua-download rua-download-curl; do
  if tmux has-session -t "$task_session" 2>/dev/null; then tmux kill-session -t "$task_session"; fi
done
sleep 2
python3 - <<'PY'
import json,re
from pathlib import Path
root=Path('/mnt/conda/wangxiaoyu/rua/cache/checkpoint_parts')
manifest=json.loads(Path('/home/wangxiaoyu/rua/checkpoint_manifest.json').read_text())
total=next(x['size'] for x in manifest['files'] if x['name']=='model.safetensors')
size=(total+7)//8
for i in range(8):
    part=root/f'part{i:02d}'
    headers=part.with_suffix('.headers')
    body=part.with_suffix('.transfer')
    ranges=re.findall(r'content-range: bytes (\d+)-(\d+)/(\d+)',headers.read_text().lower()) if headers.exists() else []
    expected=min(size,total-i*size)
    if ranges and body.exists():
        start,end,remote_total=map(int,ranges[-1]); have=start-i*size
        if remote_total==total and 0<=have<=expected and body.stat().st_size<=expected-have and part.stat().st_size>=have:
            with part.open('r+b') as output:
                output.truncate(have); output.seek(have)
                with body.open('rb') as source:
                    while block:=source.read(8*1024*1024): output.write(block)
            print('REPAIRED_PART',i,part.stat().st_size,expected)
    if part.exists() and part.stat().st_size>expected:
        backup=part.with_suffix('.untrusted-overlap')
        part.replace(backup)
        print('QUARANTINED_OVERLAPPING_PART',i)
PY
tmux new-session -d -s rua-download-curl '. /usr/local/bin/SCI_NET on >/dev/null; /mnt/conda/wangxiaoyu/rua/env/bin/python /home/wangxiaoyu/rua/parallel_checkpoint.py > /home/wangxiaoyu/rua/logs/download_curl.log 2>&1'
echo RUA_SINGLE_DOWNLOADER_RESTARTED
