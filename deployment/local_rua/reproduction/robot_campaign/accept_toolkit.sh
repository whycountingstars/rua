set -euo pipefail
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
while [ "$(stat -c%s "$RC_CODE/toolkit_verified.tar" 2>/dev/null || true)" != 89937920 ]; do sleep 5; done
python3 - <<'PY'
import pathlib,hashlib,tarfile,shutil,json,time
root=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211')
archive=root/'toolkit_verified.tar'
assert hashlib.sha256(archive.read_bytes()).hexdigest()=='3b35ccacbbc35fe6ed4650f2771510e65030d896f51e3bf8a39a898d8e01046a'
receipts=[]
with tarfile.open(archive) as handle:
    for member in handle.getmembers():
        assert member.isfile() and pathlib.Path(member.name).name==member.name
        data=handle.extractfile(member).read()
        target=root/'downloads'/member.name
        if target.exists() and hashlib.sha256(target.read_bytes()).digest()!=hashlib.sha256(data).digest():
            target.rename(target.with_name(target.name+'.failed_'+str(int(time.time()))))
        target.write_bytes(data)
        receipts.append(dict(name=member.name,bytes=len(data),sha256=hashlib.sha256(data).hexdigest()))
(root/'toolkit_transfer_verified.json').write_text(json.dumps(receipts,indent=2))
print(json.dumps(receipts),flush=True)
PY
python3 "$RC_CODE/install_toolkit.py"
/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211/cuda128/bin/nvcc --version
