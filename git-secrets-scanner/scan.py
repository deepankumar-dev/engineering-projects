#!/usr/bin/env python3
"""Entry point: python scan.py --path <repo> [--history] [--min-confidence 0.5]

See README.md for full usage and architecture notes.
"""

import sys

from secrets_scanner.cli import main

if __name__ == "__main__":
    sys.exit(main())
