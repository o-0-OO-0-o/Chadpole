"""Entry point for the packaged `chadpole.exe` (no console window)."""
import sys

from chadpole.panel import main

if __name__ == "__main__":
    sys.exit(main())
