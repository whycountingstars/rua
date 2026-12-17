set -eu
PART_ROOT=/mnt/conda/wangxiaoyu/rua/official_parts_20261209
export PYTHONPATH="$PART_ROOT/deps:/mnt/conda/wangxiaoyu/vla/openpi-env/lib/python3.11/site-packages"
export CUDA_VISIBLE_DEVICES=''
timeout 35 "$PART_ROOT/env/bin/python" -u - <<'PY'
import hashlib,json,pathlib,torch
root=pathlib.Path('/mnt/conda/wangxiaoyu/rua/official_parts_20261209')
checkpoint=torch.load(root/'PartGLEE_RN50.pth',map_location='cpu',weights_only=False)
weights=checkpoint.get('model',checkpoint)
keys=list(weights)
text=[key for key in keys if 'text_encoder' in key]
report={'checkpoint_keys':list(checkpoint) if 'model' in checkpoint else 'state_dict',
 'tensors':len(keys),'text_encoder_tensors':len(text),'text_encoder_sample':text[:8]}
print(json.dumps(report),flush=True)
assert text,'Cannot initialize language encoder without verified checkpoint weights'
code=next((root/'partglee').iterdir())
operations=[]
path=code/'projects/PartGLEE/partglee/models/pixel_decoder/ops/functions/ms_deform_attn_func.py'
original=path.read_text()
before=original.index('except ModuleNotFoundError as e:')
after=original.index('\n\nclass MSDeformAttnFunction',before)
changed=original[:before]+'except ModuleNotFoundError:\n    MSDA = None\n'+original[after:]
path.with_suffix('.py.original').write_text(original)
path.write_text(changed)
operations.append({'file':str(path.relative_to(code)),'before_sha256':hashlib.sha256(original.encode()).hexdigest(),'after_sha256':hashlib.sha256(changed.encode()).hexdigest(),'change':'Enable existing upstream PyTorch grid_sample fallback when CUDA extension is unavailable'})
path=code/'projects/PartGLEE/partglee/models/PartGLEE_Model.py'
original=path.read_text()
changed=original.replace('from transformers import CLIPTokenizer,CLIPTextModel','from transformers import CLIPTokenizer,CLIPTextModel,CLIPTextConfig')
changed=changed.replace("CLIPTextModel.from_pretrained('projects/PartGLEE/clip_vit_base_patch32')","CLIPTextModel(CLIPTextConfig.from_pretrained('projects/PartGLEE/clip_vit_base_patch32'))")
assert changed!=original
path.with_suffix('.py.original').write_text(original)
path.write_text(changed)
operations.append({'file':str(path.relative_to(code)),'before_sha256':hashlib.sha256(original.encode()).hexdigest(),'after_sha256':hashlib.sha256(changed.encode()).hexdigest(),'change':'Initialize CLIP architecture from repository config; load all text tensors from final official checkpoint, checked by inference loader'})
(root/'partglee_adaptations.json').write_text(json.dumps({'checkpoint':report,'operations':operations},indent=2))
print('PARTGLEE_ADAPTATIONS_SAVED',flush=True)
PY
