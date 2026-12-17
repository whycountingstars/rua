import argparse
import ctypes
import json
import os
import subprocess
import sys
from pathlib import Path


def parse_arguments(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--pci", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--program", required=True)
    if "--" not in argv:
        parser.error("Program arguments require -- separator")
    boundary = argv.index("--")
    return parser.parse_args(argv[:boundary]), argv[boundary + 1 :]


def main():
    args, remaining = parse_arguments(sys.argv[1:])
    lines = subprocess.check_output(
        [
            "nvidia-smi",
            "--query-gpu=index,pci.bus_id,uuid,memory.used",
            "--format=csv,noheader,nounits",
        ],
        text=True,
        timeout=15,
    )
    rows = [list(map(str.strip, line.split(","))) for line in lines.splitlines()]
    choices = [r for r in rows if r[1].lower() == args.pci.lower() and int(r[3]) < 128]
    if len(choices) != 1:
        raise RuntimeError("Expected PCI not unique and idle")
    index, pci, uuid, _ = choices[0]
    valid_uuid = uuid != "GPU-00000000-0000-0000-0000-000000000000"
    os.environ["CUDA_VISIBLE_DEVICES"] = uuid if valid_uuid else index
    import torch

    assert torch.cuda.device_count() == 1
    torch.cuda.init()
    libraries = list(
        Path(sys.prefix).glob("lib/python*/site-packages/nvidia/cuda_runtime/lib/libcudart.so*")
    )
    libraries += [
        Path(line.split()[-1])
        for line in Path("/proc/self/maps").read_text().splitlines()
        if "libcudart.so" in line and line.split()[-1].startswith("/")
    ]
    if not libraries:
        raise RuntimeError("CUDA runtime library not found for independent PCI check")
    library = ctypes.CDLL(str(libraries[0]))
    get_bus = library.cudaDeviceGetPCIBusId
    get_bus.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
    get_bus.restype = ctypes.c_int
    bus = ctypes.create_string_buffer(64)
    assert get_bus(bus, 64, 0) == 0
    actual = bus.value.decode()

    def normalize(value):
        return value.lower().split(":", 1)[1]

    if normalize(actual) != normalize(pci):
        raise RuntimeError(f"CUDA/nvidia-smi PCI mismatch: {actual} vs {pci}")
    props = torch.cuda.get_device_properties(0)
    free, total = torch.cuda.mem_get_info()
    if total - free > 256 * 1024**2:
        raise RuntimeError("Selected GPU no longer idle")
    args.out.write_text(
        json.dumps(
            dict(
                pid=os.getpid(),
                index=index,
                requested_pci=pci,
                actual_cuda_pci=actual,
                uuid=uuid,
                uuid_valid=valid_uuid,
                device=props.name,
                total_bytes=total,
                free_bytes=free,
            ),
            indent=2,
        )
    )
    print("DEVICE_VERIFIED", args.out.read_text(), flush=True)
    import runpy

    sys.argv = [args.program, *remaining]
    runpy.run_path(args.program, run_name="__main__")


if __name__ == "__main__":
    main()
