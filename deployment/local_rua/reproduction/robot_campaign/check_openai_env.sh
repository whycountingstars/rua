for py in /mnt/conda/wangxiaoyu/rua/env/bin/python /mnt/conda/wangxiaoyu/rua/coder-env/bin/python; do
 echo ===$py
 $py -c 'import sys; print(sys.version); import openai; print(openai.__file__)' 2>&1 || true
done
