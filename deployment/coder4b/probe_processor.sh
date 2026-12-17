set -eu
export OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 MKL_NUM_THREADS=4
/mnt/conda/wangxiaoyu/rua/coder-env/bin/python - <<'PY'
import json
from transformers import AutoProcessor
from PIL import Image
p=AutoProcessor.from_pretrained('/home/wangxiaoyu/rua/checkpoints/coder4b',local_files_only=True,min_pixels=65536,max_pixels=589824)
image=Image.new('RGB',(1024,1024),'blue')
messages=[{'role':'user','content':[{'type':'text','text':'What colour is this?'},{'type':'image','image':image}]}]
x=p.apply_chat_template(messages,tokenize=True,return_dict=True,return_tensors='pt',add_generation_prompt=True,enable_thinking=False)
print('PROCESSOR',p.__class__.__name__,p.image_processor)
print('ENCODED', {k:list(v.shape) for k,v in x.items()})
for thinking in (True,False):
 text=p.apply_chat_template(messages,tokenize=False,add_generation_prompt=True,enable_thinking=thinking)
 print('THINKING',thinking,repr(text[-90:]))
PY
