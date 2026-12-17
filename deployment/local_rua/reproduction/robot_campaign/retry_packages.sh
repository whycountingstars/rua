set -euo pipefail
. /usr/local/bin/SCI_NET use us2 >/dev/null
RC_ENV=/mnt/conda/wangxiaoyu/rua/robot_campaign_20261211
export PIP_DEFAULT_TIMEOUT=30 PIP_RETRIES=2 PIP_CACHE_DIR="$RC_ENV/cache/pip" TMPDIR="$RC_ENV/tmp"
export UV_CACHE_DIR="$RC_ENV/cache/uv" UV_HTTP_TIMEOUT=60
"$RC_ENV/env/bin/python" -m pip install --disable-pip-version-check --index-url https://download.pytorch.org/whl/cu128 torch==2.8.0 torchvision==0.23.0
"$RC_ENV/bootstrap/bin/uv" pip install --python "$RC_ENV/env/bin/python" --index-url https://pypi.org/simple \
    numpy==1.26.4 opencv-python-headless==4.10.0.84 transforms3d==0.4.2 sapien==3.0.0b1 \
    scipy==1.10.1 mplib==0.2.1 gymnasium==0.29.1 trimesh==4.4.3 open3d==0.18.0 \
    imageio==2.34.2 'pydantic>=2.5' 'PyYAML>=6' zarr==2.18.2 huggingface_hub==0.25.0 \
    h5py imageio-ffmpeg rich av matplotlib termcolor scikit-learn pycollada rtree \
    ftfy regex einops ninja setuptools==69.5.1 wheel packaging toppra warp-lang==1.12.0
