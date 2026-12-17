import hashlib
import json
from pathlib import Path

root=Path('/home/wangxiaoyu/rua/checkpoints')
report={}
for model in ['coder4b','B2_qwen35_4b']:
    base=root/model
    report[model]={name:hashlib.sha256((base/name).read_bytes()).hexdigest()
                   for name in ['tokenizer.json','tokenizer_config.json','chat_template.jinja']}
    tokenizer=json.loads((base/'tokenizer.json').read_text())
    report[model]['stop_tokens']=[r for r in tokenizer['added_tokens']
                                  if r['id'] in [248046,248044]]
print(json.dumps(report,indent=2),flush=True)
