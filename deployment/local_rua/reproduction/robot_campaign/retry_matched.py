import runpy
import sys
from pathlib import Path

import matched_entry

original = runpy.run_path


def run_with_attempt(path, *args, **kwargs):
    if Path(path).name == "episode.py":
        sys.argv.extend(["--attempt", "2"])
    return original(path, *args, **kwargs)


if __name__ == "__main__":
    runpy.run_path = run_with_attempt
    matched_entry.main()
