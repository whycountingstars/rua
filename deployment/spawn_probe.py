"""Diagnose the active interpreter's real multiprocessing import path."""

import multiprocessing as mp
import os
import sys


def worker():
    print("WORKER_START", os.getpid(), sys.executable, flush=True)
    import numpy

    print("WORKER_NUMPY_OK", numpy.__version__, flush=True)


if __name__ == "__main__":
    print("PARENT_IMPORTS_OK", flush=True)
    print("PARENT", os.getpid(), sys.executable, flush=True)
    child = mp.get_context("spawn").Process(target=worker)
    child.start()
    child.join(20)
    print("WORKER_EXIT", child.exitcode, flush=True)
    if child.is_alive():
        child.terminate()
        child.join()
        raise SystemExit(2)
