for py in /mnt/conda/wangxiaoyu/rua/env/bin/python /mnt/conda/wangxiaoyu/rua/coder-env/bin/python; do
 echo ===$py
 $py -m pip cache list 2>/dev/null | grep -i openai | head || true
done
find /mnt/conda/wangxiaoyu/rua -iname 'openai*' -maxdepth 5 2>/dev/null | head || true
