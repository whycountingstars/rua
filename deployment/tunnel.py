"""Forward the task's loopback-only VLA service over the existing SSH route."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "远程算力"))
from tunnel_207 import main  # noqa: E402

if __name__ == "__main__":
    if len(sys.argv) == 1:
        sys.argv += ["--local-port", "18105", "--remote-port", "18105"]
    main()
