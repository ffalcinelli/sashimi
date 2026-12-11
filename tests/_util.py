# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Fabio Falcinelli
"""Shared helpers for the test suite."""

import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
SAMPLES = ROOT / "docs" / "samples"
RENDER_PY = SRC / "sashimi" / "render.py"
SYNC_PY = SRC / "sashimi-accent-sync.py"


def load(name, path):
    """Import a script (possibly with a dash in its name) as a module."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def f3d_available():
    """True if render.py can import the f3d bindings (re-exec included)."""
    try:
        return subprocess.run([sys.executable, "-I", str(RENDER_PY), "--check"],
                              capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False
