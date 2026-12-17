import ctypes
from pathlib import Path


def pci_bus_id(device=0):
    import torch

    torch.cuda.init()
    paths = {
        line.split()[-1]
        for line in Path("/proc/self/maps").read_text().splitlines()
        if "libcudart.so" in line and line.split()[-1].startswith("/")
    }
    if len(paths) != 1:
        raise RuntimeError(f"Expected one loaded CUDA runtime, found {len(paths)}")
    runtime = ctypes.CDLL(paths.pop())
    buffer = ctypes.create_string_buffer(64)
    function = runtime.cudaDeviceGetPCIBusId
    function.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
    function.restype = ctypes.c_int
    result = function(buffer, len(buffer), device)
    if result:
        raise RuntimeError(f"CUDA PCI query failed: {result}")
    return buffer.value.decode()
