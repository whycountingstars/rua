set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
cat > "$RC_CODE/download_torch_alt.py" <<'PY'
import hashlib,json,pathlib,time,urllib.request
root=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211')
name='torch-2.8.0+cu128-cp310-cp310-manylinux_2_28_x86_64.whl'
url='https://download.pytorch.org/whl/cu128/torch-2.8.0%2Bcu128-cp310-cp310-manylinux_2_28_x86_64.whl'
target=root/'downloads'/name
size=889148606
expected='0c96999d15cf1f13dd7c913e0b21a9a355538e6cfc10861a17158320292f5954'
for attempt in range(12):
    offset=target.stat().st_size if target.exists() else 0
    if offset==size: break
    end=min(size-1,offset+32*1024*1024-1)
    try:
        req=urllib.request.Request(url,headers={'Range':f'bytes={offset}-{end}'})
        with urllib.request.urlopen(req,timeout=40) as response:
            assert response.status==206 and response.headers.get('Content-Range')==f'bytes {offset}-{end}/{size}'
            data=response.read(end-offset+2)
            assert len(data)==end-offset+1
        with target.open('ab') as handle: handle.write(data)
        print(json.dumps(dict(bytes=target.stat().st_size,total=size)),flush=True)
        if target.stat().st_size<size:
            for start in range(target.stat().st_size,size,32*1024*1024):
                end=min(size-1,start+32*1024*1024-1)
                req=urllib.request.Request(url,headers={'Range':f'bytes={start}-{end}'})
                with urllib.request.urlopen(req,timeout=40) as response:
                    assert response.status==206 and response.headers.get('Content-Range')==f'bytes {start}-{end}/{size}'
                    data=response.read(end-start+2)
                    assert len(data)==end-start+1
                with target.open('ab') as handle: handle.write(data)
                print(json.dumps(dict(bytes=target.stat().st_size,total=size)),flush=True)
    except Exception as error:
        print(json.dumps(dict(attempt=attempt,error=type(error).__name__)),flush=True)
        time.sleep(3)
h=hashlib.sha256()
with target.open('rb') as handle:
    while data:=handle.read(8*1024*1024): h.update(data)
assert target.stat().st_size==size and h.hexdigest()==expected
receipt=dict(file=name,bytes=size,sha256=expected,verified=True,source='official_download.pytorch.org_alias')
(root/'downloads/torch_alt.verified.json').write_text(json.dumps(receipt,indent=2))
print(json.dumps(receipt),flush=True)
PY
tmux new-session -d -s rua-rc-torch-alt-207 "source /usr/local/bin/SCI_NET use us2 >/dev/null; python3 -u '$RC_CODE/download_torch_alt.py' > '$RC_CODE/logs/torch_alt207.log' 2>&1; printf '%s\\n' \"\$?\" > '$RC_CODE/torch_alt207.exit'"
