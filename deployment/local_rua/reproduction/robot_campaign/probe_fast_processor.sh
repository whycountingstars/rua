set -euo pipefail
export CUDA_VISIBLE_DEVICES="" HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false
/mnt/conda/wangxiaoyu/rua/coder-env/bin/python - <<'PY'
import hashlib,json,pathlib,time
started=time.perf_counter()
root=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211/overnight_20261212')
out=root/'fast_processor_probe_v1'
out.mkdir(exist_ok=False)
report={'scope':'exact_released_processor_actual_CPU_image_tokenization_no_model_no_generation','status':'started'}
try:
 import torch,transformers
 from transformers import AutoProcessor
 from PIL import Image
 processor=AutoProcessor.from_pretrained(root/'fast_delivery/checkpoint_config',local_files_only=True)
 image_path=next((root/'baseline_v1/move_can_pot_d885e5/campaign/evidence').rglob('*.png'))
 image=Image.open(image_path).convert('RGB')
 messages=[{'role':'user','content':[{'type':'text','text':'Inspect this scene.'},{'type':'image','image':image}]}]
 tools=[{'type':'function','function':{'name':'python','description':'Run a Python cell.','parameters':{'type':'object','properties':{'code':{'type':'string'}},'required':['code']}}}]
 inputs=processor.apply_chat_template(messages,tools=tools,enable_thinking=False,add_generation_prompt=True,tokenize=True,return_dict=True,return_tensors='pt')
 report.update(status='passed',torch=torch.__version__,transformers=transformers.__version__,processor_class=type(processor).__name__,image_processor_class=type(processor.image_processor).__name__,inputs={key:{'shape':list(value.shape),'dtype':str(value.dtype),'device':str(value.device)} for key,value in inputs.items()},image_file=str(image_path),image_file_sha256=hashlib.sha256(image_path.read_bytes()).hexdigest(),image_size=list(image.size))
except Exception as exc:
 report.update(status='failed',error_type=type(exc).__name__,error=str(exc))
report['elapsed_seconds']=time.perf_counter()-started
(out/'review.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report))
PY
