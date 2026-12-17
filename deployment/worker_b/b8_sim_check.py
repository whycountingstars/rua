import importlib
import json
import os
import sys
from pathlib import Path

BASE=Path('/home/wangxiaoyu/rua/worker_b8')
sys.path.insert(0,str(BASE/'sim_deps'))
os.environ['MUJOCO_GL']='egl'
os.environ['PYOPENGL_PLATFORM']='egl'
assets=BASE/'LIBERO-PRO/liberopro/liberopro/assets/scenes/living_room'
if not assets.exists():
    assets.symlink_to(BASE/'sim_deps/EXTRA_ASSETS/scenes/living_room',target_is_directory=True)
modules={name:importlib.import_module(name) for name in ['numpy','mujoco','robosuite','gym','bddl']}

print(json.dumps(dict(versions={name:getattr(module,'__version__','unreported')
                               for name,module in modules.items()},
                     assets_exist=assets.exists(),dependencies=str(BASE/'sim_deps'))),flush=True)
for name in ['numpy','mujoco','robosuite']:
    module=sys.modules[name]
    print(name,module.__file__,flush=True)
