"""Compatibility entry point for 1.x users."""

import sys
from pathlib import Path

from repo_guard.patches import check

if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve(), sys.argv[2])
