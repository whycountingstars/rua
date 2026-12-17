import json
import platform
import shutil

import torch

print(json.dumps(dict(machine=platform.machine(),cxx11abi=torch._C._GLIBCXX_USE_CXX11_ABI,
                      nvcc=shutil.which('nvcc'),cuda=torch.version.cuda)),flush=True)
