"""Entry point for the packaged `tadpole-controls.exe` (no console window)."""
import sys

from tadpole_controls.panel import main

if __name__ == "__main__":
    sys.exit(main())
