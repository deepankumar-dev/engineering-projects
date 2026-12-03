#!/usr/bin/env python
"""Entry point: python explain.py /path/to/project --depth simple|intermediate|deep"""

import sys

from explainer.cli import main

if __name__ == "__main__":
    sys.exit(main())
