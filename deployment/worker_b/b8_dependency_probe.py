import importlib.metadata
import json
from pathlib import Path

for name in ['numpy','mujoco','scipy','numba','gym','gymnasium','h5py','imageio','Pillow',
             'lxml','easydict','PyOpenGL','glfw','termcolor','bddl','robosuite']:
    try:
        version=importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        version=None
    print(json.dumps(dict(package=name,version=version)),flush=True)
for root in ['/mnt/conda/wangxiaoyu/rua/cache','/mnt/conda/wangxiaoyu/vla/cache']:
    paths=[str(p) for p in Path(root).rglob('*') if p.is_file()
           and any(n in p.name.lower() for n in ['robosuite','bddl','gym-','mujoco'])]
    print(json.dumps(dict(cache=root,matching=paths[:30])),flush=True)
