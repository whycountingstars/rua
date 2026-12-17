set -eu
/mnt/conda/wangxiaoyu/rua/coder-env/bin/python - <<'PY'
import json,hashlib
from transformers import AutoProcessor
p=AutoProcessor.from_pretrained('/home/wangxiaoyu/rua/checkpoints/coder4b',local_files_only=True,min_pixels=256*256,max_pixels=768*768)
print(json.dumps(dict(processor=type(p).__name__,image_processor=type(p.image_processor).__name__,image_options=p.image_processor.to_dict()),default=str))
messages=[dict(role='user',content='Say OK')]
for flag in [False,True]:
 text=p.apply_chat_template(messages,tokenize=False,add_generation_prompt=True,enable_thinking=flag)
 print(json.dumps(dict(thinking=flag,tail=text[-160:],sha256=hashlib.sha256(text.encode()).hexdigest())))
PY
