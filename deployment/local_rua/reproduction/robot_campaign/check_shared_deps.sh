for py in /mnt/conda/wangxiaoyu/rua/env/bin/python /mnt/conda/wangxiaoyu/rua/coder-env/bin/python; do
 echo ===$py
 $py -c 'import curobo;print("curobo",curobo.__file__)' 2>&1 || true
 $py -c 'import sapien;print("sapien",sapien.__file__)' 2>&1 || true
 $py -c 'import openai;print("openai",openai.__file__)' 2>&1 || true
done
