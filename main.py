#!/usr/bin/env python3
"""
PyBeans entry point.

Usage:
    python main.py
"""

import sys

from pybeans.app import run
from pybeans import ai  # noqa: F401  (registers built-in AI providers)


if __name__ == "__main__":
    sys.exit(run())
