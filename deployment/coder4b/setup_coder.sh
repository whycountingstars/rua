set -eu
root=/home/wangxiaoyu/rua
runtime=/mnt/conda/wangxiaoyu/rua
. /usr/local/bin/SCI_NET on >/dev/null
export UV_CACHE_DIR="$runtime/cache/uv" HF_HUB_DISABLE_XET=1 TMPDIR="$runtime/tmp" UV_DEFAULT_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple
mkdir -p "$runtime/tmp" "$root/logs"
if ! test -x "$runtime/coder-env/bin/python"; then
  /mnt/conda/wangxiaoyu/vla/openpi-env/bin/python -m venv "$runtime/coder-env"
fi
"$runtime/coder-env/bin/python" - <<'PY'
import sysconfig
from pathlib import Path
site = Path(sysconfig.get_paths()['purelib'])
(site / 'shared_torch.pth').write_text("import site; site.addsitedir('/mnt/conda/wangxiaoyu/vla/openpi-env/lib/python3.11/site-packages')\n")
PY
/mnt/conda/wangxiaoyu/vla/tools/uv/bin/uv pip install --no-deps --python "$runtime/coder-env/bin/python" 'transformers==5.3.0' 'huggingface-hub>=1.3,<2' 'tokenizers>=0.22,<=0.23' 'typer>=0.20,<1' 'safetensors>=0.4.3' 'accelerate>=1.12,<1.13'
/mnt/conda/wangxiaoyu/vla/tools/uv/bin/uv pip install --no-deps --python "$runtime/coder-env/bin/python" httpx httpcore h11 anyio sniffio certifi idna rich markdown-it-py mdurl pygments shellingham annotated-doc click jsonschema attrs referencing rpds-py jsonschema-specifications
"$runtime/coder-env/bin/python" - <<'PY'
import json, torch, transformers, accelerate, huggingface_hub
from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration
from pathlib import Path
report = dict(torch=torch.__version__, transformers=transformers.__version__, accelerate=accelerate.__version__, huggingface_hub=huggingface_hub.__version__)
print(report)
Path('/home/wangxiaoyu/rua/logs/coder_environment.json').write_text(json.dumps(report, indent=2))
PY
