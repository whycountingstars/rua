set -eu
root=/home/wangxiaoyu/rua
runtime=/mnt/conda/wangxiaoyu/rua
mkdir -p "$root" "$root/logs" "$root/checkpoints" "$runtime/cache" "$runtime/tmp"
export TMPDIR="$runtime/tmp"
export UV_CACHE_DIR="$runtime/cache/uv"
export HF_HOME="$runtime/cache/huggingface"
export HF_HUB_DISABLE_XET=1
export HF_HUB_DOWNLOAD_TIMEOUT=120
export PIP_CACHE_DIR="$runtime/cache/pip"
export OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 MKL_NUM_THREADS=4
if command -v SCI_NET >/dev/null 2>&1; then . SCI_NET on >/dev/null; fi
if ! test -d "$root/RPent/rpent"; then tar -xzf "$root/source.tar.gz" -C "$root"; fi
if ! test -x "$runtime/env/bin/python"; then
  /mnt/conda/wangxiaoyu/vla/openpi-env/bin/python -m venv --system-site-packages "$runtime/env"
fi
"$runtime/env/bin/python" - <<'PY'
import sysconfig
from pathlib import Path
site = Path(sysconfig.get_paths()['purelib'])
(site / 'vla_shared_runtime.pth').write_text("import site; site.addsitedir('/mnt/conda/wangxiaoyu/vla/openpi-env/lib/python3.11/site-packages')\n")
PY
uv=/mnt/conda/wangxiaoyu/vla/tools/uv/bin/uv
if ! test -f "$uv"; then uv=$(command -v uv); fi
"$uv" pip install --python "$runtime/env/bin/python" --no-deps -e "$root/RPent" -e "$root/openpi" "$root/rpent_rlinf-0.3.0-py3-none-any.whl"
"$uv" pip install --python "$runtime/env/bin/python" omegaconf hydra-core 'huggingface-hub<1' 'pydantic>=2' 'pydantic-ai-slim>=2.1' fastapi 'mcp<2' portalocker 'transformers>=4.57.1,<4.58' einops
"$uv" pip install --no-deps --python "$runtime/env/bin/python" ray==2.47.1 hydra-core==1.3.2 torchdata==0.11.0 accelerate==1.12.0 pytest pluggy iniconfig
"$runtime/env/bin/python" "$root/parallel_checkpoint.py"
