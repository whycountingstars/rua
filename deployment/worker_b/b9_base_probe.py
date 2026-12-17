import hashlib
import json
from pathlib import Path

base=Path('/home/wangxiaoyu/rua/checkpoints/B2_qwen35_4b')
report=dict(path=str(base),exists=base.exists())
if base.exists():
    report['files']=[dict(name=p.name,size=p.stat().st_size) for p in base.iterdir() if p.is_file()]
    for name in ['config.json','model.safetensors.index.json','generation_config.json']:
        path=base/name
        if path.exists():
            raw=path.read_bytes()
            report[name]=dict(sha256=hashlib.sha256(raw).hexdigest(),content=json.loads(raw))
print(json.dumps(report),flush=True)
