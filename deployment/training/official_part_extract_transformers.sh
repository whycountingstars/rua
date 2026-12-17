set -eu
timeout 20 python3 -u - <<'PY'
import pathlib,zipfile
root=pathlib.Path('/mnt/conda/wangxiaoyu/rua/official_parts_20261209')
wheel=pathlib.Path('/home/wangxiaoyu/rua/part_a_20261209/official/transformers-4.40.2-py3-none-any.whl')
with zipfile.ZipFile(wheel) as archive:archive.extractall(root/'deps')
print('TRANSFORMERS_440_EXTRACTED',flush=True)
PY
