import sys
from pathlib import Path

from .run import run_bundle

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "engine-info":
        from .engine_info import main

        sys.exit(main())
    sys.exit(run_bundle(Path(sys.argv[1] if len(sys.argv) > 1 else "/bundle")))
