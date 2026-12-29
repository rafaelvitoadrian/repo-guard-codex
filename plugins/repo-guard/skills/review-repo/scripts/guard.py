"""Run the bundled CLI without installation, including under Python -I."""

import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from repo_guard.cli import main

    raise SystemExit(main())
