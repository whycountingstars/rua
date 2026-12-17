set -e
/mnt/conda/wangxiaoyu/rua/env/bin/python -m pip install --disable-pip-version-check openai
/mnt/conda/wangxiaoyu/rua/env/bin/python -c 'import openai; print(openai.__version__)'
