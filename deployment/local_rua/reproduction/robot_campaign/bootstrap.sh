set -euo pipefail
. /usr/local/bin/SCI_NET use us2 >/dev/null
RC_CODE=/home/wangxiaoyu/rua/robot_campaign_20261211
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
mkdir -p "$RC_ENV/cache" "$RC_ENV/tmp" "$RC_CODE/logs"
export TMPDIR="$RC_ENV/tmp" PIP_CACHE_DIR="$RC_ENV/cache/pip" UV_CACHE_DIR="$RC_ENV/cache/uv"
export HF_HOME="$RC_ENV/cache/huggingface" OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
export MAX_JOBS=2
export PIP_DEFAULT_TIMEOUT=35 PIP_RETRIES=2
if [ ! -x "$RC_ENV/bootstrap/bin/python" ]; then
    /mnt/conda/wangxiaoyu/rua/env/bin/python -m venv "$RC_ENV/bootstrap"
fi
"$RC_ENV/bootstrap/bin/python" -m pip install uv --disable-pip-version-check
if [ ! -x "$RC_ENV/env/bin/python" ]; then
    "$RC_ENV/bootstrap/bin/uv" venv --python 3.10 --seed "$RC_ENV/env"
fi
"$RC_ENV/env/bin/python" -m pip install --disable-pip-version-check torch==2.8.0 torchvision==0.23.0
"$RC_ENV/env/bin/python" -m pip install --disable-pip-version-check \
    numpy==1.26.4 opencv-python-headless==4.10.0.84 transforms3d==0.4.2 sapien==3.0.0b1 \
    scipy==1.10.1 mplib==0.2.1 gymnasium==0.29.1 trimesh==4.4.3 open3d==0.18.0 \
    imageio==2.34.2 'pydantic>=2.5' 'PyYAML>=6' zarr==2.18.2 huggingface_hub==0.25.0 \
    h5py imageio-ffmpeg rich av matplotlib termcolor scikit-learn pycollada rtree \
    ftfy regex einops ninja setuptools==69.5.1 wheel packaging 'nvidia-cuda-nvcc-cu12==12.8.93'
"$RC_ENV/env/bin/python" - <<'PY'
import importlib.metadata as m, json, pathlib, sys, time
root=pathlib.Path('/home/wangxiaoyu/rua/robot_campaign_20261211')
versions={name:m.version(name) for name in ['torch','torchvision','numpy','sapien','mplib','open3d','nvidia-cuda-nvcc-cu12']}
(root/'environment_installed.json').write_text(json.dumps(dict(python=sys.version,versions=versions,time=time.time()),indent=2))
print('ENV_PACKAGES_INSTALLED',json.dumps(versions),flush=True)
PY
